"""Frozen-App smoke for the course quest interaction contract."""
from __future__ import annotations

import os
from functools import wraps
from tempfile import TemporaryDirectory


def _with_isolated_data_dir(run):
    """Keep packaged UI smoke state out of the user's real data directory."""
    @wraps(run)
    def isolated():
        previous_data_dir = os.environ.get("DEBRIEF_DATA_DIR")
        with TemporaryDirectory(prefix="debrief-quest-flow-smoke-") as raw:
            os.environ["DEBRIEF_DATA_DIR"] = raw
            try:
                return run()
            finally:
                if previous_data_dir is None:
                    os.environ.pop("DEBRIEF_DATA_DIR", None)
                else:
                    os.environ["DEBRIEF_DATA_DIR"] = previous_data_dir

    return isolated


@_with_isolated_data_dir
def run_packaged_quest_flow_smoke() -> int:
    import hashlib
    import json
    from pathlib import Path
    import time

    os.environ["DEBRIEF_REDUCE_MOTION"] = "0"

    from PySide6.QtCore import QAbstractAnimation, QEvent, QPointF, Qt
    from PySide6.QtGui import QFont, QMouseEvent
    from PySide6.QtWidgets import QApplication, QWidget

    from ..engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        retry_exercise_quality_issues,
    )
    from ..engine.gameful_learning import QuestBeat, quest_beat_for_grade
    from .app_navigation_rail import AppNavigationRail
    from .curriculum_view import CurriculumView, _QuestBeatOverlay
    from .lesson_page import _LessonAssistField
    from .onboarding_overlay import mark_seen
    from .shell_command_rail import ShellCommandRail

    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))
    audit_dir_raw = os.environ.get("DEBRIEF_QA_QUEST_MOTION_DIR", "").strip()
    audit_dir = Path(audit_dir_raw).expanduser().resolve() if audit_dir_raw else None
    screenshots: dict[str, str] = {}
    visible_content_pixels: dict[str, int] = {}
    if audit_dir is not None:
        audit_dir.mkdir(parents=True, exist_ok=True)

    def wait_until(predicate, label: str, timeout: float = 2.5) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            app.processEvents()
            if predicate():
                return
            time.sleep(0.01)
        raise RuntimeError(f"quest motion timed out: {label}")

    def capture(widget: QWidget, name: str) -> None:
        if audit_dir is None:
            return
        path = audit_dir / name
        image = widget.grab()
        if not image.save(str(path)) or path.stat().st_size < 10_000:
            raise RuntimeError(f"quest motion screenshot was not preserved: {name}")
        rendered = image.toImage()
        content_pixels = sum(
            1
            for y in range(12, image.height() - 12, 2)
            for x in range(12, image.width() - 12, 2)
            if rendered.pixelColor(x, y).lightness() >= 80
        )
        if content_pixels < 500:
            raise RuntimeError(
                f"quest motion screenshot has no visible content: "
                f"{name} ({content_pixels} pixels)"
            )
        screenshots[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        visible_content_pixels[name] = content_pixels

    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    overlay.setGeometry(host.rect())
    host.show()

    overlay.play(QuestBeat(
        "story_intro", "MISSION 01 / 03", "找到异步入口",
        "先读证据，再完成最小实验。", "focus", 1800,
    ))
    if overlay._animation.state() != QAbstractAnimation.State.Running:
        raise RuntimeError("quest story entrance animation did not start")
    first_input = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(overlay.width() - 24, overlay.height() - 24),
        QPointF(overlay.width() - 24, overlay.height() - 24),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    app.sendEvent(overlay, first_input)
    app.processEvents()
    if not overlay.isVisible() or overlay._progress != 1.0:
        raise RuntimeError("first quest input skipped the story instead of revealing it")
    wait_until(lambda: overlay._continue_button.isVisible(), "story action")
    if not overlay.isVisible() or not overlay.is_blocking_beat():
        raise RuntimeError("quest story beat did not enter its blocking state")
    capture(host, "01-story-intro.png")
    overlay.dismiss()

    overlay.play(quest_beat_for_grade("correct"))
    if overlay._animation.state() != QAbstractAnimation.State.Running:
        raise RuntimeError("correct-answer feedback animation did not start")
    wait_until(
        lambda: overlay._auto_dismiss_timer.isActive(),
        "correct feedback auto-dismiss",
    )
    if not overlay.uses_transient_feedback():
        raise RuntimeError("correct-answer feedback did not enter transient mode")
    if overlay._continue_button.isVisible():
        raise RuntimeError("correct-answer feedback exposed a duplicate continue action")
    if not overlay.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents):
        raise RuntimeError("correct-answer feedback blocks the lesson underneath")
    capture(host, "02-correct.png")
    wait_until(lambda: not overlay.isVisible(), "correct feedback dismissal")
    if overlay._auto_dismiss_timer.isActive():
        raise RuntimeError("correct-answer timer remained active after dismissal")

    chain_beat = quest_beat_for_grade("correct", correct_chain=3)
    if chain_beat.kind != "correct_chain":
        raise RuntimeError("correct chain did not produce its own feedback beat")
    overlay.play(chain_beat)
    wait_until(lambda: overlay._auto_dismiss_timer.isActive(), "chain feedback")
    capture(host, "03-correct-chain.png")
    wait_until(lambda: not overlay.isVisible(), "chain feedback dismissal")

    repair_beat = quest_beat_for_grade("wrong", support_level=2)
    overlay.play(repair_beat)
    if overlay._animation.state() != QAbstractAnimation.State.Running:
        raise RuntimeError("repair-route entrance animation did not start")
    wait_until(lambda: overlay._continue_button.isVisible(), "repair action")
    if not overlay.is_blocking_beat() or overlay._continue_button.text() != "开始修复":
        raise RuntimeError("repair route is missing its explicit recovery action")
    capture(host, "04-repair-open.png")
    overlay.dismiss()

    repaired_beat = quest_beat_for_grade("correct", repaired=True)
    if repaired_beat.kind != "repair_complete":
        raise RuntimeError("repaired answer did not produce route-restored feedback")
    overlay.play(repaired_beat)
    wait_until(lambda: overlay._auto_dismiss_timer.isActive(), "repair completion")
    capture(host, "05-repair-complete.png")
    wait_until(lambda: not overlay.isVisible(), "repair completion dismissal")
    host.close()

    mark_seen()
    curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/debrief-quest-motion",
        generated_at="2026-07-24T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="找到异步入口", status="current"),
            LessonSpec(id="lesson-2", title="验证恢复顺序", status="pending"),
        ],
        details={
            "lesson-1": LessonDetail(
                exercises=[Exercise(grade="correct")],
            ),
        },
    )
    view = CurriculumView()
    view.resize(1280, 820)
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "lesson-1", "state": "available"},
        {"lesson_id": "lesson-2", "state": "locked-risk"},
    ])
    view.lesson_completed.connect(
        lambda _lesson_id: view.set_game_states([
            {"lesson_id": "lesson-1", "state": "archived"},
            {"lesson_id": "lesson-2", "state": "available"},
        ])
    )
    view.show()
    app.processEvents()
    view._on_lesson_completed("lesson-1")
    wait_until(
        lambda: view._beat_overlay._continue_button.isVisible(),
        "settlement action",
    )
    if view._beat_overlay.visible_settlement_stage_count() != 3:
        raise RuntimeError("settlement did not reveal all three evidence stages")
    capture(view, "06-settlement.png")
    view._beat_overlay.dismiss()
    wait_until(
        lambda: (
            view._active_lesson_id == "lesson-2"
            and view._body_stack.currentIndex() == 1
            and view._beat_overlay.is_blocking_beat()
        ),
        "next quest direct open",
    )
    capture(view, "07-next-quest-opened.png")
    wait_until(
        lambda: view._beat_overlay._continue_button.isVisible(),
        "next quest action",
    )
    if view._beat_overlay._continue_button.text() != "进入关卡":
        raise RuntimeError("next quest did not expose its explicit entry action")

    view.set_daily_quest(
        {"completed": 1, "target": 1, "done": True, "current_streak": 3},
        animate=True,
    )
    view.show_quest_feedback("correct")
    wait_until(
        lambda: view._beat_overlay._auto_dismiss_timer.isActive(),
        "visible-page feedback timer",
    )
    view.hide()
    app.processEvents()
    active_after_hide = {
        "ambient": view._timer.isActive(),
        "feedback_timer": view._beat_overlay._auto_dismiss_timer.isActive(),
        "feedback_animation": (
            view._beat_overlay._animation.state()
            != QAbstractAnimation.State.Stopped
        ),
        "unlock_animation": (
            view._quest_map._reveal_animation.state()
            != QAbstractAnimation.State.Stopped
        ),
        "daily_animation": (
            view._quest_map._daily_pulse._animation.state()
            != QAbstractAnimation.State.Stopped
        ),
        "learning_cue_animation": (
            view._learning_cue._animation.state()
            != QAbstractAnimation.State.Stopped
        ),
    }
    if any(active_after_hide.values()) or view._beat_overlay.isVisible():
        raise RuntimeError(
            f"hidden course retained visual work: {active_after_hide}"
        )
    view.close()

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

    assist_host = QWidget()
    assist = _LessonAssistField("先拆开执行顺序和结果去向。", assist_host)
    assist.show()
    app.processEvents()
    if assist.accessibleName() != "卡点证据拆解":
        raise RuntimeError("packaged repair handoff still uses assistant persona language")
    if assist._ask_btn.text() != "梳理证据":
        raise RuntimeError("packaged repair handoff is missing its evidence action")
    assist.close()

    navigation = AppNavigationRail(assist_host)
    commands = ShellCommandRail(assist_host)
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
    assist_host.close()

    if audit_dir is not None:
        report = {
            "schema_version": 1,
            "passed": True,
            "reduce_motion": False,
            "beats": [
                "story_intro",
                "checkpoint_clear",
                "correct_chain",
                "repair_open",
                "repair_complete",
                "lesson_complete",
                "next_quest_unlock",
            ],
            "hidden_visual_work": active_after_hide,
            "screenshots": screenshots,
            "visible_content_pixels": visible_content_pixels,
        }
        (audit_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print("quest flow smoke passed")
    return 0

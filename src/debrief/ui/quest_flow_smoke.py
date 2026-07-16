"""Frozen-App smoke for the course quest interaction contract."""
from __future__ import annotations


def run_packaged_quest_flow_smoke() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QWidget

    from ..engine.gameful_learning import QuestBeat
    from .curriculum_view import _QuestBeatOverlay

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
    host.close()
    print("quest flow smoke passed")
    return 0

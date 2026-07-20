"""Render the blocking and transient quest-beat accessibility states."""
from __future__ import annotations

import argparse
import os
from io import BytesIO
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("DEBRIEF_REDUCE_MOTION", "1")
os.environ.setdefault(
    "DEBRIEF_DATA_DIR",
    str(Path("/private/tmp/debrief-render-audit") / Path(__file__).stem),
)
os.environ.setdefault("DEBRIEF_USE_KEYCHAIN", "0")

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QFont, QPixmap
from PySide6.QtWidgets import QApplication

from debrief.engine.curriculum_planner import (
    CodeRef,
    Curriculum,
    Exercise,
    LessonDetail,
    LessonSpec,
)
from debrief.ui import theme
from debrief.ui.curriculum_view import CurriculumView


SIZE = (1400, 920)


def _fixture() -> tuple[Curriculum, LessonSpec]:
    current = LessonSpec(
        id="async-route",
        title="理解异步任务与等待点",
        part=1,
        concept_refs=["async", "await", "事件循环"],
        user_code_refs=[
            CodeRef(
                file="src/debrief/app/curriculum_controller.py",
                lines=[180, 212],
                why_relevant="把项目证据接入逐关教学。",
            )
        ],
        estimated_minutes=7,
        status="current",
    )
    detail = LessonDetail(
        content_md="先观察项目里的等待点，再预测任务恢复顺序。",
        exercises=[Exercise(intro="哪一行真正暂停了当前协程？")],
    )
    return Curriculum(
        project_id=1,
        project_path="/workspace/debrief",
        generated_at="2026-07-17T18:00:00",
        language="Python",
        skeleton=[
            current,
            LessonSpec(id="memory", title="把 Agent 轨迹接入项目记忆", part=2),
            LessonSpec(id="recovery", title="验证错误恢复与重试回路", part=3),
        ],
        details={current.id: detail},
    ), current


def _capture(view: CurriculumView, path: Path) -> None:
    app = QApplication.instance()
    assert app is not None
    for _ in range(3):
        app.processEvents()
        view.repaint()
    pixmap = QPixmap(view.size())
    pixmap.fill(QColor(theme.BG))
    view.render(pixmap)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    Image.open(BytesIO(bytes(buffer.data()))).convert("RGB").save(path)


def main(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))
    curriculum, current = _fixture()
    view = CurriculumView()
    view.resize(*SIZE)
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": current.id, "state": "available"},
        {"lesson_id": "memory", "state": "locked-risk"},
        {"lesson_id": "recovery", "state": "locked-risk"},
    ])
    view.show()

    view._open_lesson(current.id)
    view._beat_overlay._animation.stop()
    view._beat_overlay._set_progress(1.0)
    view._beat_overlay._show_continue()
    _capture(view, output / "02-blocking-beat-isolated.png")

    view._beat_overlay.dismiss()
    view.show_quest_feedback("correct", correct_chain=3)
    view._beat_overlay._animation.stop()
    view._beat_overlay._auto_dismiss_timer.stop()
    view._beat_overlay._set_progress(1.0)
    _capture(view, output / "03-transient-feedback-keeps-course.png")
    view.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    main(args.output_dir)

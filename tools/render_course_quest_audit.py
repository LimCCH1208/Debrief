"""Render the course-map and event-driven quest animation acceptance set."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("DEBRIEF_REDUCE_MOTION", "0")
os.environ.setdefault(
    "DEBRIEF_DATA_DIR",
    str(Path("/private/tmp/debrief-render-audit") / Path(__file__).stem),
)
os.environ.setdefault("DEBRIEF_USE_KEYCHAIN", "0")

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QFont, QPixmap
from PySide6.QtWidgets import QApplication

from debrief.engine.curriculum_planner import CodeRef, Curriculum, Exercise, LessonDetail, LessonSpec
from debrief.engine.gameful_learning import lesson_settlement_beat
from debrief.ui.curriculum_view import CurriculumView
from debrief.ui.onboarding_overlay import mark_seen
from debrief.ui import theme


SIZE = (1400, 920)


def _fixture() -> tuple[Curriculum, LessonSpec]:
    ref = CodeRef(
        file="src/debrief/app/curriculum_controller.py",
        lines=[180, 212],
        why_relevant="把 Agent 轨迹、项目证据和练习状态接入同一条复盘路线。",
    )
    current = LessonSpec(
        id="async-route",
        title="理解异步任务与等待点",
        part=2,
        concept_refs=["async", "await", "事件循环"],
        user_code_refs=[ref],
        estimated_minutes=7,
        status="current",
    )
    lessons = [
        LessonSpec(id="entry", title="确认项目入口与启动路径", part=1, status="completed"),
        current,
        LessonSpec(id="memory", title="把 Agent 轨迹接入项目记忆", part=2),
        LessonSpec(id="recovery", title="验证错误恢复与重试回路", part=3),
    ]
    detail = LessonDetail(
        content_md="先观察项目里的等待点，再预测任务恢复顺序。",
        exercises=[
            Exercise(
                intro="哪一行真正暂停了当前协程？",
                grade="correct",
                checkpoint_role="understanding",
            ),
            Exercise(
                intro="把等待点迁移到头像上传任务，哪一步需要 await？",
                grade="correct",
                checkpoint_role="transfer",
            ),
        ],
    )
    return Curriculum(
        project_id=1,
        project_path="/workspace/debrief",
        generated_at="2026-07-15T20:00:00",
        skeleton=lessons,
        details={current.id: detail},
    ), current


def _capture(widget: CurriculumView, path: Path) -> Image.Image:
    app = QApplication.instance()
    assert app is not None
    for _ in range(3):
        app.processEvents()
        widget.repaint()
    pixmap = QPixmap(widget.size())
    pixmap.fill(QColor(theme.BG))
    widget.render(pixmap)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    from io import BytesIO

    image = Image.open(BytesIO(bytes(buffer.data()))).convert("RGB")
    image.save(path)
    return image


def main(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))
    mark_seen()
    curriculum, current = _fixture()
    view = CurriculumView()
    view.resize(*SIZE)
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "entry", "state": "archived"},
        {"lesson_id": current.id, "state": "available"},
        {"lesson_id": "memory", "state": "locked-risk"},
        {"lesson_id": "recovery", "state": "locked-risk"},
    ])
    view.set_daily_quest({"completed": 0, "target": 1, "done": False, "current_streak": 0})
    view.show()
    _capture(view, output / "01-course-map-daily-active.png")

    view.set_daily_quest(
        {"completed": 1, "target": 1, "done": True, "current_streak": 6},
        animate=True,
    )
    view._quest_map._daily_pulse._animation.stop()
    daily_frames: list[Image.Image] = []
    for index in range(11):
        view._quest_map._daily_pulse._set_response_progress(index / 10)
        daily_frames.append(_capture(view, output / f".daily-{index:02d}.png"))
    daily_frames[0].save(
        output / "02-daily-signal-complete.gif",
        save_all=True,
        append_images=daily_frames[1:],
        duration=[70] * 10 + [700],
        loop=0,
        optimize=True,
    )
    daily_frames[5].save(output / "02-daily-signal-complete-mid.png")
    daily_frames[-1].save(output / "03-course-map-daily-complete.png")
    for frame in output.glob(".daily-*.png"):
        frame.unlink()

    view.resize(1040, 760)
    _capture(view, output / "03b-course-map-daily-complete-narrow.png")
    view.resize(*SIZE)

    view._quest_map.reveal_quest(current.id)
    view._quest_map._reveal_animation.stop()
    unlock_frames: list[Image.Image] = []
    for index in range(13):
        view._quest_map._set_reveal_progress(index / 12)
        unlock_frames.append(_capture(view, output / f".unlock-{index:02d}.png"))
    unlock_frames[0].save(
        output / "04-route-unlock.gif",
        save_all=True,
        append_images=unlock_frames[1:],
        duration=[65] * 12 + [700],
        loop=0,
        optimize=True,
    )
    unlock_frames[6].save(output / "04-route-unlock-mid.png")
    for frame in output.glob(".unlock-*.png"):
        frame.unlink()
    view.resize(1040, 760)
    view._quest_map._set_reveal_progress(0.5)
    view._map_scroll.ensureWidgetVisible(view._quest_map._nodes[current.id], 80, 170)
    _capture(view, output / "04b-route-unlock-narrow.png")
    view.resize(*SIZE)

    view._open_lesson(current.id)
    view._beat_overlay._animation.stop()
    frames: list[Image.Image] = []
    for index in range(13):
        view._beat_overlay._set_progress(index / 12)
        frames.append(_capture(view, output / f".frame-{index:02d}.png"))
    view._beat_overlay._show_continue()
    frames.append(_capture(view, output / ".frame-13.png"))
    frames[0].save(
        output / "05-mission-entry.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[65] * 13 + [900],
        loop=0,
        optimize=True,
    )
    frames[7].save(output / "05-mission-entry-mid.png")
    for frame in output.glob(".frame-*.png"):
        frame.unlink()

    view._beat_overlay.dismiss()
    view.show_quest_feedback("correct", correct_chain=3)
    view._beat_overlay._animation.stop()
    frames = []
    for index in range(13):
        view._beat_overlay._set_progress(index / 12)
        frames.append(_capture(view, output / f".frame-{index:02d}.png"))
    view._beat_overlay._show_continue()
    view._beat_overlay._auto_dismiss_timer.stop()
    frames.append(_capture(view, output / ".frame-13.png"))
    frames[0].save(
        output / "06-chain-feedback.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[65] * 13 + [900],
        loop=0,
        optimize=True,
    )
    frames[7].save(output / "06-chain-feedback-mid.png")
    for frame in output.glob(".frame-*.png"):
        frame.unlink()

    view._beat_overlay.dismiss()
    view.show_quest_feedback("wrong", support_level=2)
    view._beat_overlay._animation.stop()
    view._beat_overlay._set_progress(0.72)
    view._beat_overlay._auto_dismiss_timer.stop()
    _capture(view, output / "06b-repair-route.png")

    view._beat_overlay.dismiss()
    view._beat_overlay.play(
        lesson_settlement_beat(
            current,
            exercises=curriculum.details[current.id].exercises,
            xp=30,
            next_title="把 Agent 轨迹接入项目记忆",
        )
    )
    view._beat_overlay._animation.stop()
    frames = []
    for index in range(13):
        view._beat_overlay._set_progress(index / 12)
        frames.append(_capture(view, output / f".settlement-{index:02d}.png"))
    view._beat_overlay._show_continue()
    frames.append(_capture(view, output / ".settlement-13.png"))
    frames[0].save(
        output / "07-mastery-receipt.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[80] * 13 + [1000],
        loop=0,
        optimize=True,
    )
    frames[-1].save(output / "07-mastery-receipt.png")
    for frame in output.glob(".settlement-*.png"):
        frame.unlink()
    view.resize(860, 720)
    _capture(view, output / "07b-mastery-receipt-narrow.png")
    view.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "output_dir",
        type=Path,
        nargs="?",
        default=Path("docs/audits/build_843_quest_flow"),
    )
    args = parser.parse_args()
    main(args.output_dir)

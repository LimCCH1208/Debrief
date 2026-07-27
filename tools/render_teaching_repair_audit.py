"""Render the evidence-backed repair loop used after a learner misses a checkpoint."""
from __future__ import annotations

import argparse
import os
from io import BytesIO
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
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from debrief.engine.curriculum_planner import CodeRef, Exercise, LessonDetail, LessonSpec
from debrief.ui import theme
from debrief.ui.lesson_page import LessonPage


SIZE = (1180, 820)


def _spec() -> LessonSpec:
    return LessonSpec(
        id="async-repair",
        title="看懂 await 以后，结果去了哪里",
        part=2,
        concept_refs=["await", "返回值"],
        user_code_refs=[
            CodeRef(
                file="src/debrief/app/curriculum_controller.py",
                lines=[432, 438],
                why_relevant="判分结果先写回当前练习，再保存课程证据。",
            )
        ],
        estimated_minutes=6,
        status="current",
    )


def _content() -> str:
    return """## 1. 你将学会
学完这关，你能沿着一行 await 找出等待对象、返回值和下一步。

## 2. 它是什么
把异步读取想成提交一份查询：提交不等于结果已经回来。代码真正走到 await 时，当前任务才会等候；结果回来以后，再交给等号左侧的名字。

## 3. 用法逐步拆
```python
trace = await agent.read_history(project)
```
先找到 await 右侧的调用，再看等号左侧谁接住结果，所以 trace 保存的是 read_history 返回的内容。

## 4. 你的项目里在哪用了
`src/debrief/app/curriculum_controller.py` 第 432-438 行先接收判分结果，再把课程状态写回缓存。

## 5. 容易踩的坑
创建任务不代表已经拿到结果；也不要把 await 误解成暂停整个程序。

## 6. 关键点总结
- 先找等待对象
- 再找结果去向
- 最后看恢复位置
"""


def _root() -> Exercise:
    return Exercise(
        type="predict_output",
        intro="执行完这两行后，result 保存什么？",
        code="task = create_task(load_trace())\nresult = await task",
        expected_output="load_trace 返回的结果",
        hint="创建任务和等待结果是两个动作。",
        explanation="先创建 task，再由 await 等它完成，所以 result 接住 load_trace 的返回值。",
        user_answer="task 本身",
        grade="wrong",
        feedback="你把“任务对象”当成了“任务完成后的结果”。先找真正等待发生在哪一行。",
    )


def _repair(*, complete: bool = False) -> Exercise:
    return Exercise(
        type="predict_output",
        intro="只观察这一行：await 完成以后，值交给谁？",
        code="result = await load_trace()",
        expected_output="result",
        hint="先找等号左侧，不需要分析函数内部。",
        explanation="先等待 load_trace 返回，再执行赋值，所以返回值交给 result。",
        user_answer="result" if complete else "",
        grade="correct" if complete else "",
        feedback="这次你把等待对象和结果去向分开了。" if complete else "",
        repair_for=0,
    )


def _pending_grade() -> Exercise:
    return Exercise(
        type="predict_output",
        intro="执行完这两行后，result 保存什么？",
        code="task = create_task(load_trace())\nresult = await task",
        expected_output="load_trace 返回的结果",
        hint="创建任务和等待结果是两个动作。",
        explanation="先创建 task，再由 await 等它完成，所以 result 接住 load_trace 的返回值。",
        user_answer="load_trace 返回的结果",
    )


def _capture(app: QApplication, page: LessonPage, path: Path) -> Image.Image:
    page.resize(*SIZE)
    page.show()
    for _ in range(4):
        app.processEvents()
        page.repaint()
    page._scroll.verticalScrollBar().setValue(page._scroll.verticalScrollBar().maximum())
    app.processEvents()
    pixmap = QPixmap(page.size())
    pixmap.fill(QColor(theme.BG))
    page.render(pixmap)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    image = Image.open(BytesIO(bytes(buffer.data()))).convert("RGB")
    image.save(path)
    return image


def main(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))
    spec = _spec()

    wrong = LessonPage()
    wrong.show_lesson(spec, LessonDetail(
        content_md=_content(),
        user_code_refs=spec.user_code_refs,
        exercises=[_root()],
    ))
    wrong.show_progress_award(0, {
        "event_type": "exercise_wrong",
        "xp": 0,
        "support_level": 2,
        "progress": {"total_xp": 80, "current_streak": 4},
    })
    _capture(app, wrong, output / "01-miss-keeps-evidence.png")
    wrong.close()

    repairing = LessonPage()
    repairing.show_lesson(spec, LessonDetail(
        content_md=_content(),
        user_code_refs=spec.user_code_refs,
        exercises=[_root(), _repair()],
    ))
    repairing.show_retry_capped(
        "这道题已经缩到一个代码行为。先把证据拆成“哪一行先发生、结果去了哪里”，"
        "再回到当前微练习；已有进度不会丢。"
    )
    _capture(app, repairing, output / "02-small-repair-and-evidence-reset.png")
    repairing.close()

    interrupted = LessonPage()
    interrupted.show_lesson(spec, LessonDetail(
        content_md=_content(),
        user_code_refs=spec.user_code_refs,
        exercises=[_root()],
    ))
    interrupted.show_retry_failure(
        "模型连接中断，当前答案和错题证据已经保留。"
    )
    _capture(app, interrupted, output / "03-repair-generation-recovery.png")
    interrupted.close()

    grade_interrupted = LessonPage()
    grade_interrupted.show_lesson(spec, LessonDetail(
        content_md=_content(),
        user_code_refs=spec.user_code_refs,
        exercises=[_pending_grade()],
    ))
    grade_interrupted.show_grade_failure(
        "async-repair#0",
        "上次判分因应用退出而中断。答案已经保留，请重新判分。",
    )
    _capture(
        app,
        grade_interrupted,
        output / "04-grade-crash-recovery.png",
    )
    grade_interrupted.close()

    repaired = LessonPage()
    repaired.show_lesson(spec, LessonDetail(
        content_md=_content(),
        user_code_refs=spec.user_code_refs,
        exercises=[_root(), _repair(complete=True)],
    ))
    repaired.show_progress_award(1, {
        "event_type": "exercise_repaired",
        "xp": 15,
        "support_level": 0,
        "progress": {"total_xp": 95, "current_streak": 4},
    })
    _capture(app, repaired, output / "04-repair-complete.png")
    repaired.close()

    pulse = LessonPage()
    pulse.show_lesson(spec, LessonDetail(
        content_md=_content(),
        user_code_refs=spec.user_code_refs,
        exercises=[_root(), _repair()],
    ))
    pulse.resize(*SIZE)
    pulse.show()
    app.processEvents()
    pulse.apply_grade_indexed(
        1,
        "correct",
        "这次你把等待对象和结果去向分开了。",
        "result",
        "先等待 load_trace 返回，再执行赋值，所以返回值交给 result。",
    )
    frames: list[Image.Image] = []
    for index in range(12):
        QTest.qWait(34)
        frames.append(_capture(app, pulse, output / f".pulse-{index:02d}.png"))
    frames[0].save(
        output / "05-repair-success-pulse.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[68] * 11 + [700],
        loop=0,
        optimize=True,
    )
    frames[6].save(output / "05-repair-success-pulse-mid.png")
    for frame in output.glob(".pulse-*.png"):
        frame.unlink()
    pulse.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    main(parser.parse_args().output_dir)

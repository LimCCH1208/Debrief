"""Render the persisted runtime receipt and its evidence-bound repair checkpoint."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("DEBRIEF_REDUCE_MOTION", "1")
os.environ.setdefault(
    "DEBRIEF_DATA_DIR",
    str(Path("/private/tmp/debrief-render-audit") / Path(__file__).stem),
)
os.environ.setdefault("DEBRIEF_USE_KEYCHAIN", "0")

from PySide6.QtCore import QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
from debrief.ui.lesson_page import LessonPage


OUTPUT = Path("docs/audits/runtime_adaptive_repair_2026-07-17")


def _settle(app: QApplication, page: LessonPage) -> None:
    for _ in range(5):
        app.processEvents()
        page.repaint()
    QTest.qWait(50)
    app.processEvents()


def main() -> None:
    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    root = Exercise(
        type="predict_output",
        intro="先预测两次 print 的先后顺序，再对照真实运行结果。",
        code="value = 2 + 2\nprint(value)\nprint('done')",
        expected_output="4\ndone",
        hint="按行观察，不要跳过第一次 print。",
        explanation="赋值先得到 4，两个 print 再按代码顺序写入标准输出。",
        user_answer="3\ndone",
        grade="wrong",
        feedback="预测与真实输出从第 1 行第 1 个字符开始不同。",
        runtime_status="passed",
        runtime_stdout="4\ndone",
        runtime_exit_code=0,
        runtime_elapsed_ms=13,
    )
    repair = Exercise(
        type="predict_output",
        intro="只修复刚才的第一处分岔：先算赋值右侧，再读第一行输出。",
        code="score = 3 + 2\nprint(score)",
        expected_output="5",
        hint="暂时忽略上一题的第二行，只跟踪 score。",
        explanation="3 + 2 先得到 5，print 再输出 score 保存的值。",
        repair_for=0,
    )
    page.show_lesson(
        LessonSpec(
            id="runtime-repair",
            title="让运行结果校准预测",
            part=1,
            concept_refs=["赋值", "执行顺序", "标准输出"],
            estimated_minutes=4,
        ),
        LessonDetail(
            content_md=(
                "## 先预测，再验证\n\n"
                "代码从上到下执行。你的预测是一条可检验的假设；"
                "本地安全沙箱返回的 stdout 是这次修复使用的事实。"
            ),
            exercises=[root, repair],
        ),
    )
    page.resize(1120, 1020)
    page.show()
    _settle(app, page)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    page._exercise_widgets[1].hide()
    page._exercise_widgets[0].show()
    _settle(app, page)
    page._scroll.verticalScrollBar().setValue(page._scroll.verticalScrollBar().maximum())
    _settle(app, page)
    if not page.grab().save(str(OUTPUT / "01-persisted-runtime-receipt.png")):
        raise RuntimeError("failed to render runtime receipt")

    page._exercise_widgets[0].hide()
    page._exercise_widgets[1].show()
    page._scroll.verticalScrollBar().setValue(page._scroll.verticalScrollBar().maximum())
    _settle(app, page)
    if not page.grab().save(str(OUTPUT / "02-evidence-bound-repair.png")):
        raise RuntimeError("failed to render repair checkpoint")

    page.close()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


if __name__ == "__main__":
    main()

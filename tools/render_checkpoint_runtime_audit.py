"""Render deterministic checkpoint receipts backed by the real macOS sandbox."""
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

from PIL import Image
from PySide6.QtCore import QBuffer, QEvent, QIODevice
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from debrief.engine.exercise_sandbox import run_exercise_code
from debrief.ui.lesson_page import PredictOutputWidget


OUTPUT = Path("docs/audits/build_910_execution_playground_2026-07-17")


def capture(widget: PredictOutputWidget, path: Path) -> Image.Image:
    app = QApplication.instance()
    assert app is not None
    for _ in range(3):
        app.processEvents()
        widget.repaint()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    widget.grab().save(buffer, "PNG")
    from io import BytesIO

    image = Image.open(BytesIO(bytes(buffer.data()))).convert("RGB")
    image.save(path)
    return image


def render_scene(
    app: QApplication,
    *,
    name: str,
    code: str,
    prediction: str,
    grade: str,
    expected: str,
    feedback: str,
    explanation: str,
    size: tuple[int, int],
) -> None:
    result = run_exercise_code(code, timeout=5.0)
    widget = PredictOutputWidget(
        intro="先预测程序结果，再用一次安全运行确认判断。",
        code=code,
        ex_type="predict_output",
        language="Python",
    )
    widget._submitted_answer = prediction
    widget._on_runtime_done(
        result.exit_code,
        result.stdout,
        result.stderr,
        result.elapsed_ms,
    )
    widget.show_feedback(grade, feedback, expected, explanation)
    widget.resize(*size)
    widget.show()
    for _ in range(4):
        app.processEvents()
        widget.repaint()
    QTest.qWait(40)
    app.processEvents()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    capture(widget, OUTPUT / name)
    widget.close()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def render_animation(app: QApplication) -> None:
    code = "steps = ['读取', '验证']\nprint(' -> '.join(steps))\n"
    result = run_exercise_code(code, timeout=5.0)
    widget = PredictOutputWidget(
        intro="让代码信号穿过真实行节点，抵达安全沙箱结果。",
        code=code,
        ex_type="predict_output",
        language="Python",
    )
    widget._submitted_answer = "读取 -> 验证"
    widget._on_runtime_done(result.exit_code, result.stdout, result.stderr, result.elapsed_ms)
    widget.show_feedback(
        "correct",
        "执行顺序判断成立。",
        "读取 -> 验证",
        "列表顺序没有改变，join 按原顺序连接两个步骤。",
    )
    widget.resize(980, 640)
    widget.show()
    widget._execution_theatre._animation.stop()
    frames: list[Image.Image] = []
    for index in range(13):
        widget._execution_theatre.set_animation_phase(index / 12)
        frames.append(capture(widget, OUTPUT / f".play-{index:02d}.png"))
    frames[0].save(
        OUTPUT / "01-execution-playground.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[70] * 12 + [900],
        loop=0,
        optimize=True,
    )
    frames[6].save(OUTPUT / "02-execution-playground-mid.png")
    for frame in OUTPUT.glob(".play-*.png"):
        frame.unlink()
    widget.close()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def main() -> None:
    app = QApplication.instance() or QApplication([])
    OUTPUT.mkdir(parents=True, exist_ok=True)
    render_animation(app)
    render_scene(
        app,
        name="03-runtime-repair.png",
        code="value = 2 + 2\nprint(value)\n",
        prediction="3",
        grade="wrong",
        expected="4",
        feedback="差异已经缩小到加法结果。",
        explanation="赋值先得到 4，print 再把这个值写入标准输出。",
        size=(980, 610),
    )
    render_scene(
        app,
        name="04-runtime-aligned.png",
        code="steps = ['读取', '验证']\nprint(' -> '.join(steps))\n",
        prediction="读取 -> 验证",
        grade="correct",
        expected="读取 -> 验证",
        feedback="执行顺序判断成立。",
        explanation="列表顺序没有改变，join 按原顺序连接两个步骤。",
        size=(980, 610),
    )
    render_scene(
        app,
        name="05-runtime-failure-narrow.png",
        code="print(missing_value)\n",
        prediction="42",
        grade="wrong",
        expected="42",
        feedback="当前预测还不能由运行结果确认。",
        explanation="变量必须先完成赋值，才能交给 print。",
        size=(720, 610),
    )


if __name__ == "__main__":
    main()

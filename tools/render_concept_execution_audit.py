"""Render deterministic concept-specific checkpoint playfields."""
from __future__ import annotations

from io import BytesIO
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
from PySide6.QtWidgets import QApplication

from debrief.engine.exercise_sandbox import run_exercise_code
from debrief.ui.lesson_page import PredictOutputWidget


OUTPUT = Path("docs/audits/build_911_concept_playfields_2026-07-17")


def _capture(widget: PredictOutputWidget, path: Path) -> Image.Image:
    app = QApplication.instance()
    assert app is not None
    for _ in range(4):
        app.processEvents()
        widget.repaint()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    widget.grab().save(buffer, "PNG")
    image = Image.open(BytesIO(bytes(buffer.data()))).convert("RGB")
    image.save(path)
    return image


def _widget(
    *,
    code: str,
    prediction: str,
    expected: str,
    explanation: str,
    grade: str = "correct",
    size: tuple[int, int] = (980, 610),
) -> PredictOutputWidget:
    result = run_exercise_code(code, timeout=5.0)
    widget = PredictOutputWidget(
        intro="先预测结果，再观察真实代码结构怎样把信号送到输出。",
        code=code,
        ex_type="predict_output",
        language="Python",
    )
    widget._submitted_answer = prediction
    widget._on_runtime_done(result.exit_code, result.stdout, result.stderr, result.elapsed_ms)
    widget.show_feedback(grade, "这一步已经由代码证据确认。", expected, explanation)
    widget.resize(*size)
    widget.show()
    widget._execution_theatre._animation.stop()
    widget._execution_theatre.set_animation_phase(1.0)
    return widget


def _render(app: QApplication, name: str, **kwargs) -> None:
    widget = _widget(**kwargs)
    _capture(widget, OUTPUT / name)
    widget.close()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _render_loop_animation(app: QApplication) -> None:
    widget = _widget(
        code="total = 0\nfor value in [2, 3]:\n    total += value\nprint(total)\n",
        prediction="5",
        expected="5",
        explanation="循环逐项读取 2 和 3，累加后的 total 最终是 5。",
    )
    frames: list[Image.Image] = []
    for index in range(13):
        widget._execution_theatre.set_animation_phase(index / 12)
        frames.append(_capture(widget, OUTPUT / f".loop-{index:02d}.png"))
    frames[0].save(
        OUTPUT / "03-loop-route.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[70] * 12 + [900],
        loop=0,
        optimize=True,
    )
    frames[-1].save(OUTPUT / "04-loop-complete.png")
    for frame in OUTPUT.glob(".loop-*.png"):
        frame.unlink()
    widget.close()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def main() -> None:
    app = QApplication.instance() or QApplication([])
    OUTPUT.mkdir(parents=True, exist_ok=True)
    _render(
        app,
        "01-state-change.png",
        code="score = 2\nscore += 3\nprint(score)\n",
        prediction="5",
        expected="5",
        explanation="score 先保存 2，再增加 3；最后输出的是更新后的状态。",
    )
    _render(
        app,
        "02-branch-structure.png",
        code="ready = True\nif ready:\n    print('开始')\nelse:\n    print('等待')\n",
        prediction="开始",
        expected="开始",
        explanation="条件决定候选出口；这里只把源码结构画出来，真实输出仍来自安全沙箱。",
    )
    _render_loop_animation(app)
    _render(
        app,
        "05-call-transfer.png",
        code="def label(value):\n    return f'ID-{value}'\nprint(label(7))\n",
        prediction="ID-7",
        expected="ID-7",
        explanation="参数进入 label，返回值再交给 print 输出。",
    )
    _render(
        app,
        "06-loop-narrow.png",
        code="for step in ['读', '练']:\n    print(step)\n",
        prediction="读\n练",
        expected="读\n练",
        explanation="循环按列表顺序处理两个元素。",
        size=(720, 610),
    )


if __name__ == "__main__":
    main()

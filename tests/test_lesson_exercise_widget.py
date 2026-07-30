from __future__ import annotations

from pathlib import Path
import time


def test_exercise_code_view_uses_project_language_highlighter(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="预测 TypeScript 输出",
        code="const answer: number = 42;\nconsole.log(answer);",
        language="TypeScript",
    )
    widget.show()
    app.processEvents()
    try:
        lexer_name = widget._code_view._browser._highlighter._lexer.name
        assert "TypeScript" in lexer_name
    finally:
        widget.close()
        app.processEvents()

def test_predict_output_widget_feedback_lifecycle(monkeypatch) -> None:
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import (
        PredictOutputWidget,
        _AnswerSourceSlot,
        _ExerciseCodeViewport,
        _ExecutionTheatre,
        _ExerciseValidationSignal,
        _LessonCommandButton,
    )

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="看这段代码会输出什么",
        code="print('<ok>')",
        ex_type="predict_output",
    )
    submitted: list[str] = []
    widget.submit_requested.connect(submitted.append)
    widget.show()
    app.processEvents()

    try:
        widget._on_submit()
        assert submitted == []
        assert isinstance(widget._answer_slot, _AnswerSourceSlot)
        assert widget._answer_slot.accessibleName() == "例题答案源槽"
        assert widget._answer_slot.uses_source_ports()
        assert isinstance(widget._code_view, _ExerciseCodeViewport)
        assert isinstance(widget._submit_btn, _LessonCommandButton)
        assert widget._type_node.accessibleName() == "例题类型源节点"
        assert widget._grade_node.accessibleName() == "例题判分源节点"
        assert widget._submit_btn.accessibleName() == "提交例题答案"
        assert not widget._submit_btn.uses_source_port()
        assert widget._submit_btn.uses_unboxed_command_glyph()
        assert "#FFFFFF" not in widget._submit_btn.styleSheet()
        assert "white" not in widget._submit_btn.styleSheet().lower()
        assert widget._code_view.accessibleName() == "例题代码证据视口"
        assert "1 行代码证据" in widget._code_view.accessibleDescription()
        assert "print('<ok>')" in widget._code_view._browser.toPlainText()
        assert widget._code_view._browser.current_line_number() == 1
        source = Path("src/debrief/ui/lesson_page.py").read_text(encoding="utf-8")
        exercise_view_source = source[
            source.index("class _ExerciseCodeViewport"):
            source.index("class PredictOutputWidget")
        ]
        assert "paint_code_depth_field" in exercise_view_source
        assert widget._answer_slot.accessibleDescription() == "等待输入答案并提交验证"

        widget._answer_input.setText("<ok>")
        widget._on_submit()
        assert submitted == ["<ok>"]
        assert widget._grade_node.text() == "判分中"
        assert widget._answer_slot.accessibleDescription() == "答案正在和预期输出对齐验证"
        assert not widget._submit_btn.isEnabled()
        assert isinstance(widget._grade_indicator, _ExerciseValidationSignal)
        assert widget._grade_indicator.accessibleName() == "例题答案验证信号"
        assert widget._grade_indicator._path.uses_source_ports()
        assert widget._grade_indicator._timer.isActive()

        widget.show_feedback("correct", "完全正确 <nice>", "<ok>", "输出来自 print")
        assert widget._grade_node.text() == "通过"
        assert widget._submit_btn.isEnabled()
        assert widget._submit_btn.text() == "继续"
        assert not widget._answer_input.isEnabled()
        assert widget._grade_indicator is None
        assert widget._answer_slot.accessibleDescription() == "答案已通过验证"
        assert not widget._feedback_view.isVisible()
        assert isinstance(widget._execution_theatre, _ExecutionTheatre)
        assert widget._execution_theatre.isVisible()
        assert widget._execution_theatre.uses_backend_bound_trace()
        assert widget._execution_theatre.uses_single_pass_animation()
        assert not widget._execution_theatre.uses_continuous_animation()
        assert widget._execution_theatre._playfield.uses_real_code_nodes()
        trace = widget._execution_theatre._trace
        assert trace is not None
        assert trace.prediction == "<ok>"
        assert trace.validated_result == "<ok>"
        assert trace.code_lines == ("print('<ok>')",)
        assert "含义与证据一致" in widget._execution_theatre._divergence.text()
        assert "完全正确 &lt;nice&gt;" in widget._feedback_view.toHtml()
        assert "&lt;ok&gt;" in widget._feedback_view.toHtml()
        assert "border-radius" not in widget._feedback_view.toHtml()
        continued: list[bool] = []
        widget.continue_requested.connect(lambda: continued.append(True))
        widget._submit_btn.click()
        assert continued == [True]
    finally:
        widget.close()


def test_execution_playground_resolves_without_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="预测输出",
        code="value = 2 + 2\nprint(value)",
        ex_type="predict_output",
    )
    widget._submitted_answer = "4"
    widget.show_feedback("correct", "判断成立。", "4", "赋值完成后再输出。")
    try:
        theatre = widget._execution_theatre
        assert theatre._phase == 1.0
        assert theatre._playfield._phase == 1.0
        assert theatre._animation.state() == QAbstractAnimation.State.Stopped
        assert theatre._trace.code_lines == ("value = 2 + 2", "print(value)")
        assert theatre._trace.scene_kind == "state"
        assert theatre._trace.scene_label == "状态变化"
        assert theatre._trace.scene_cues == ("value <- 2 + 2",)
        assert "不代表未记录的分支或循环次数" in theatre._playfield.accessibleDescription()
    finally:
        widget.close()
        app.processEvents()


def test_predict_output_widget_mcq_submit(monkeypatch) -> None:
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget, _ChoiceSourceOption, _ExerciseValidationSignal

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="选出正确输出",
        code="",
        ex_type="mcq",
        options=["A. 1", "B. 2", "C. 3"],
    )
    submitted: list[str] = []
    widget.submit_requested.connect(submitted.append)
    widget.show()
    app.processEvents()

    try:
        widget._on_submit()
        assert submitted == []
        assert all(isinstance(button, _ChoiceSourceOption) for button in widget._mcq_buttons)
        assert all(button.uses_source_port() for button in widget._mcq_buttons)
        assert widget._mcq_buttons[1].text() == "2"
        assert widget._mcq_buttons[1].toolTip() == "B. 2"
        assert widget._mcq_buttons[1].accessibleName() == "选择题源选项 B"
        assert widget._mcq_buttons[1].accessibleDescription() == "可选择 B: B. 2"

        widget._mcq_buttons[1].setChecked(True)
        assert widget._mcq_buttons[1].accessibleDescription() == "已选择 B: B. 2"
        widget._on_submit()
        assert submitted == ["B"]
        assert widget._grade_node.text() == "判分中"
        assert isinstance(widget._grade_indicator, _ExerciseValidationSignal)
        assert all(not button.isEnabled() for button in widget._mcq_buttons)
    finally:
        widget.close()


def test_grading_failure_restores_answer_and_allows_resubmit(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(intro="预测输出", code="print(1)")
    submitted: list[str] = []
    widget.submit_requested.connect(submitted.append)
    widget._answer_input.setText("1")
    widget._on_submit()

    widget.show_grading_failure("网络超时，答案已保留。")

    assert widget._grade == ""
    assert not widget._answered
    assert widget._answer_input.isEnabled()
    assert widget._answer_input.text() == "1"
    assert widget._submit_btn.isEnabled()
    assert widget._submit_btn.text() == "重新判分"
    assert widget._answer_slot.accessibleDescription() == "判分暂未完成，答案仍可重新提交"
    assert "网络超时" in widget._feedback_view.toPlainText()

    widget._on_submit()
    assert submitted == ["1", "1"]
    widget.close()
    app.processEvents()


def test_runtime_save_failure_keeps_answer_and_requires_fresh_validation(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="结果是多少？",
        code="print(4)",
        ex_type="predict_output",
    )
    widget._answer_input.setText("4")
    widget._submitted_answer = "4"
    widget._runtime_receipt = object()
    widget._answered = True
    widget._grade = "correct"
    widget._answer_input.setEnabled(False)
    widget._submit_btn.setText("继续")

    widget.show_runtime_save_failure(
        "代码已经运行，但运行回执没有安全保存。请重新运行验证。"
    )

    assert widget._answer_input.text() == "4"
    assert widget._answer_input.isEnabled()
    assert widget._runtime_receipt is None
    assert not widget._answered
    assert widget._grade == ""
    assert widget._grade_node.text() == "待重跑"
    assert widget._submit_btn.text() == "重新运行验证"
    assert widget._submit_btn.isEnabled()
    assert widget._submit_btn.accessibleName() == "重新运行并保存当前答案验证"
    assert widget.runtime_persistence_failed()
    assert "运行记录未保存" in widget._feedback_view.toPlainText()
    assert "请重新运行验证" in widget._feedback_view.toPlainText()

    widget.close()
    app.processEvents()


def test_exercise_widget_restores_cached_text_and_choice_answers(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    text_widget = PredictOutputWidget(
        intro="预测输出",
        code="print(1)",
        user_answer="1",
    )
    choice_widget = PredictOutputWidget(
        intro="选择等待动作",
        code="",
        ex_type="mcq",
        options=["A. 删除", "B. 等待", "C. 退出"],
        user_answer="B",
    )
    explanation_widget = PredictOutputWidget(
        intro="程序从哪里开始，又会怎样处理后面的指令？",
        code="",
        ex_type="describe_state",
    )

    assert text_widget._answer_input.text() == "1"
    assert choice_widget._mcq_buttons[1].isChecked()
    assert explanation_widget._answer_input.placeholderText() == "用自己的话写出判断依据和结果"
    assert explanation_widget._type_node.text() == "简述判断"
    assert explanation_widget._code_view is None

    text_widget.close()
    choice_widget.close()
    explanation_widget.close()
    app.processEvents()


def test_predict_output_hint_uses_receipt_node(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget, _LessonHintCommandButton

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="看这段代码会输出什么",
        code="print(user.name)",
        hint="先确认 user.name 的值，再看 print 输出。",
        ex_type="predict_output",
    )
    widget.resize(640, 420)
    widget.show()
    app.processEvents()

    try:
        assert isinstance(widget._hint_btn, _LessonHintCommandButton)
        assert widget._hint_btn.accessibleName() == "查看例题提示"
        assert "light-bulb" not in widget._hint_btn.styleSheet()
        assert "border: none" in widget._hint_btn.styleSheet()

        widget._hint_btn.click()
        assert widget._hint_btn.text() == "提示: 先确认 user.name 的值，再看 print 输出。"
        assert widget._hint_btn.toolTip() == "先确认 user.name 的值，再看 print 输出。"
        assert widget._hint_btn.accessibleDescription() == "例题提示: 先确认 user.name 的值，再看 print 输出。"
        assert not widget._hint_btn.isEnabled()
    finally:
        widget.close()


def test_predict_output_validation_signal_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="看这段代码会输出什么",
        code="print('ok')",
        ex_type="predict_output",
    )
    widget.show()
    app.processEvents()

    try:
        widget._answer_input.setText("ok")
        widget._on_submit()
        app.processEvents()

        assert widget._grade_indicator is not None
        assert widget._grade_indicator.isVisible()
        assert not widget._grade_indicator._timer.isActive()
    finally:
        widget.close()


def test_predict_output_binds_real_sandbox_stdout_into_theatre(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.exercise_sandbox import ExerciseRunResult
    from debrief.ui import lesson_page

    monkeypatch.setattr(
        lesson_page,
        "run_exercise_code",
        lambda _code, timeout, stop_event=None, language="Python": ExerciseRunResult(
            0, "4\n", "", 17
        ),
    )
    app = QApplication.instance() or QApplication([])
    widget = lesson_page.PredictOutputWidget(
        intro="结果是多少？",
        code="value = 2 + 2\nprint(value)",
        ex_type="predict_output",
        language="Python",
    )
    attempts: list[tuple[str, str, str, int, int]] = []
    widget.runtime_finished.connect(lambda *args: attempts.append(args))
    widget._answer_input.setText("3")
    widget.show()
    app.processEvents()

    try:
        widget._on_submit()
        deadline = time.monotonic() + 2
        while widget._runtime_receipt is None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert widget._runtime_receipt is not None
        widget.show_feedback("wrong", "再看加法结果。", "4", "2 + 2 会得到 4。")

        trace = widget._execution_theatre._trace
        assert trace is not None
        assert trace.validated_result == "4"
        assert trace.runtime_status == "passed"
        assert widget._execution_theatre._runtime.isVisible()
        assert widget._execution_theatre._runtime.text() == "安全沙箱通过 · 17ms"
        assert "安全沙箱" in widget._execution_theatre._source.text()
        assert attempts == [("value = 2 + 2\nprint(value)", "4\n", "", 0, 17)]
    finally:
        widget.close()
        app.processEvents()


def test_describe_state_runs_code_without_claiming_stdout_as_answer(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.exercise_sandbox import ExerciseRunResult
    from debrief.ui import lesson_page

    monkeypatch.setattr(
        lesson_page,
        "run_exercise_code",
        lambda _code, timeout, stop_event=None, language="Python": ExerciseRunResult(
            0, "", "", 13
        ),
    )
    app = QApplication.instance() or QApplication([])
    widget = lesson_page.PredictOutputWidget(
        intro="对象保存了什么？",
        code=(
            "class Counter:\n"
            "    def __init__(self):\n"
            "        self.count = 0\n\n"
            "c = Counter()"
        ),
        ex_type="describe_state",
        language="Python",
    )
    widget._answer_input.setText("c.count 保存数字 0")
    widget.show()
    app.processEvents()

    try:
        widget._on_submit()
        deadline = time.monotonic() + 2
        while widget._runtime_receipt is None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert widget._runtime_receipt is not None

        widget.show_feedback(
            "correct",
            "状态判断正确。",
            "c.count 保存数字 0",
            "初始化时把 0 保存到了 count。",
        )

        trace = widget._execution_theatre._trace
        assert trace is not None
        assert trace.validated_result == "c.count 保存数字 0"
        assert trace.divergence == "课程判分通过 · 代码已在安全沙箱执行"
        assert trace.runtime_status == "passed"
        assert "安全沙箱" in widget._execution_theatre._source.text()
    finally:
        widget.close()
        app.processEvents()


def test_late_sandbox_result_upgrades_existing_model_trace(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="结果是多少？",
        code="print('real')",
        ex_type="predict_output",
    )
    widget._submitted_answer = "guess"
    widget.show_feedback("wrong", "再看输出。", "fallback", "print 会写入 stdout。")
    assert widget._execution_theatre._trace.validated_result == "fallback"

    widget._on_runtime_done(0, "real\n", "", 9)

    trace = widget._execution_theatre._trace
    assert trace.validated_result == "real"
    assert trace.runtime_status == "passed"
    assert trace.divergence == "第 1 行第 1 个字符开始不同"
    widget.close()
    app.processEvents()


def test_non_python_checkpoint_does_not_claim_python_sandbox(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.exercise_sandbox import ExerciseRuntimeSupport
    from debrief.ui import lesson_page

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(
        lesson_page,
        "exercise_runtime_support",
        lambda language: ExerciseRuntimeSupport(
            False,
            str(language),
            "Node.js",
            "未找到 Node.js",
        ),
    )
    widget = lesson_page.PredictOutputWidget(
        intro="预测输出",
        code="console.log(4);",
        ex_type="predict_output",
        language="TypeScript",
    )
    widget._answer_input.setText("4")
    widget._on_submit()
    widget.show_feedback("correct", "判断成立。", "4", "console.log 输出 4。")

    assert not widget._runtime_eligible
    assert widget._runtime_support.detail == "未找到 Node.js"
    assert "本机暂不运行 TypeScript" in widget._subtitle.text()
    assert "未找到 Node.js" in widget._subtitle.text()
    assert widget._runtime_thread is None
    assert widget._execution_theatre._trace.runtime_status == ""
    assert not widget._execution_theatre._runtime.isVisible()
    assert widget._execution_theatre._source.text() == "验证来源 · 课程模型 + 项目证据"
    widget.close()
    app.processEvents()


def test_toml_checkpoint_is_presented_as_read_only_evidence(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise
    from debrief.ui.lesson_page import PredictOutputWidget, _restored_runtime_receipt

    app = QApplication.instance() or QApplication([])
    exercise = Exercise(
        type="predict_output",
        intro="安装后运行 greet 会做什么？",
        code='[project.gui-scripts]\ngreet = "hello.cli:say_hello"',
        expected_output="导入 hello.cli 并调用 say_hello",
        language="TOML",
        runtime_status="failed",
        runtime_error="NameError: name 'project' is not defined",
        runtime_exit_code=1,
    )
    widget = PredictOutputWidget(
        intro=exercise.intro,
        code=exercise.code,
        ex_type=exercise.type,
        language=exercise.language,
        runtime_required=False,
    )

    assert widget._language_name == "TOML"
    assert not widget._runtime_eligible
    assert widget._type_node.text() == "读证据"
    assert widget._answer_input.placeholderText() == "写下这段证据说明的行为"
    assert _restored_runtime_receipt(exercise) is None
    widget.close()
    app.processEvents()


def test_typescript_checkpoint_passes_language_to_local_runtime(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.exercise_sandbox import (
        ExerciseRunResult,
        ExerciseRuntimeSupport,
    )
    from debrief.ui import lesson_page

    app = QApplication.instance() or QApplication([])
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        lesson_page,
        "exercise_runtime_support",
        lambda language: ExerciseRuntimeSupport(
            True,
            str(language),
            "Node.js v24.0.0",
            executable="/usr/bin/node",
        ),
    )
    monkeypatch.setattr(
        lesson_page,
        "run_exercise_code",
        lambda code, timeout, stop_event=None, language="Python": (
            calls.append((code, language))
            or ExerciseRunResult(0, "4\n", "", 11)
        ),
    )
    widget = lesson_page.PredictOutputWidget(
        intro="预测输出",
        code="const answer: number = 4;\nconsole.log(answer);",
        ex_type="predict_output",
        language="TypeScript",
    )
    widget._answer_input.setText("4")
    widget.show()
    app.processEvents()

    try:
        widget._on_submit()
        deadline = time.monotonic() + 2
        while widget._runtime_receipt is None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)

        assert widget._runtime_receipt is not None
        assert calls == [
            (
                "const answer: number = 4;\nconsole.log(answer);",
                "TypeScript",
            )
        ]
        widget.show_feedback(
            "correct",
            "判断成立。",
            "4",
            "console.log 输出 4。",
        )
        assert widget._execution_theatre._trace.runtime_status == "passed"
        assert "安全沙箱" in widget._execution_theatre._source.text()
    finally:
        widget.close()
        app.processEvents()


def test_predict_output_source_fields_do_not_use_material_or_pill_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/lesson_page.py"
    ).read_text(encoding="utf-8")

    combined = source[
        source.index("class _AnswerSourceSlot"):
        source.index("class _ExecutionPlayfield")
    ] + source[
        source.index("class PredictOutputWidget"):
        source.index("class _CheckpointSourcePort")
    ]

    for token in (
        "_AnswerMaterialSlot",
        "_type_pill",
        "_grade_pill",
        "_pill_qss",
        "type_pill",
        "grade_pill",
        "Material",
        "Pill",
        "pill",
        "材料槽",
        "border-radius",
        "drawEllipse",
        "QRadialGradient",
        "glow",
        "orbit",
        "QRadioButton",
        "Radio",
        "radio",
    ):
        assert token not in combined
    assert "class _AnswerSourceSlot" in combined
    assert "class _ChoiceSourceOption" in combined
    assert "_type_node" in combined
    assert "_grade_node" in combined
    assert "_paint_panel_field" in combined
    assert "uses_source_ports" in combined

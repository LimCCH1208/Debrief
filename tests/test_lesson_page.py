from __future__ import annotations

from pathlib import Path


def test_lesson_markdown_splits_examples_into_accessible_sections() -> None:
    from debrief.ui.lesson_page import _split_md_into_paragraphs

    paragraphs = _split_md_into_paragraphs(
        "## 3. 用法逐步拆\n"
        "先理解规则。\n\n"
        "### 例子 1：导入整个模块\n"
        "第一段内容。\n\n"
        "### 例子 2：只导入一个名字\n"
        "第二段内容。\n\n"
        "## 4. 回到项目\n"
        "查看真实证据。"
    )

    assert [part.splitlines()[0] for part in paragraphs] == [
        "## 3. 用法逐步拆",
        "### 例子 1：导入整个模块",
        "### 例子 2：只导入一个名字",
        "## 4. 回到项目",
    ]


def test_stepper_bar_checkpoint_states(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui import theme
    from debrief.ui.lesson_page import _CheckpointSourcePort, _StepperBar, _StepperProgressAperture

    app = QApplication.instance() or QApplication([])
    stepper = _StepperBar()
    stepper.show()
    app.processEvents()

    try:
        assert stepper.accessibleName() == "复盘节点检查点"
        assert stepper.accessibleDescription() == (
            "当前：阅读本节讲解 · 完成后选择“验证”"
        )
        assert stepper._caption.text() == (
            "当前：阅读本节讲解 · 完成后选择“验证”"
        )
        assert isinstance(stepper._nodes[0]._port, _CheckpointSourcePort)
        assert stepper._nodes[0].accessibleName() == "复盘检查点 01: 理解"
        assert stepper._nodes[0]._port.accessibleName() == "复盘检查点端口 01"
        assert stepper._nodes[0]._port.uses_source_port()
        assert isinstance(stepper._progress, _StepperProgressAperture)
        assert stepper._progress.isHidden()
        assert stepper._progress.accessibleName() == "复盘进度"
        assert stepper._progress.uses_source_ports()
        assert stepper._progress.uses_black_field_lumen()
        assert stepper._progress.uses_breathing_progress_aperture()
        assert stepper._progress.uses_micro_field_accents()
        assert stepper._progress.uses_twinkling_star_specks()
        assert stepper._progress.uses_rotating_wire_geometry()
        assert stepper._progress.accessibleDescription() == "复盘进度 1/3"
        requested: list[int] = []
        stepper.stage_requested.connect(requested.append)
        stepper._nodes[1].click()
        assert requested == [1]
        assert not stepper._nodes[2].isEnabled()
        assert not hasattr(stepper, "_jump_button")

        stepper.set_step(1)
        assert stepper._current == 1
        assert stepper._caption.text() == "当前检查点: 先确认理解，再完成迁移"
        assert stepper.accessibleDescription() == "当前检查点: 先确认理解，再完成迁移"
        assert stepper._progress.accessibleDescription() == "复盘进度 2/3"
        assert theme.STATUS_MASTERED in stepper._connectors[0].styleSheet()

        stepper.set_step(2)
        assert stepper._current == 2
        assert stepper._caption.text() == "当前检查点: 归档当前复盘节点"
        assert stepper._nodes[2].isEnabled()
    finally:
        stepper.close()


def test_stepper_checkpoint_source_ports_do_not_use_orb_or_material_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/lesson_page.py"
    ).read_text(encoding="utf-8")

    combined = source[
        source.index("class _CheckpointSourcePort"):
        source.index("class _LessonSignalMap")
    ]

    for token in (
        "_CheckpointOrb",
        "CheckpointOrb",
        "Orb",
        "orb",
        "material checkpoint",
        "Material",
        "material",
        "drawEllipse",
        "QRadialGradient",
        "RoundCap",
        "RoundJoin",
    ):
        assert token not in combined
    assert "class _CheckpointSourcePort" in combined
    assert "class _StepperProgressAperture" in combined
    assert "uses_black_field_lumen" in combined
    assert "uses_breathing_progress_aperture" in combined
    assert "uses_micro_field_accents" in combined
    assert "paint_black_field_lumen" in combined
    assert "uses_twinkling_star_specks" in combined
    assert "uses_rotating_wire_geometry" in combined
    assert "_paint_signal_specks" in combined
    assert "_paint_wire_prism" not in combined
    assert "paint_twinkling_star_specks" in combined
    assert "paint_rotating_wire_geometry" in combined
    assert "_port" in combined
    assert "uses_source_port" in combined


def test_stepper_progress_aperture_respects_reduced_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import _StepperProgressAperture

    app = QApplication.instance() or QApplication([])
    progress = _StepperProgressAperture(3)
    progress.show()
    app.processEvents()

    try:
        assert not progress._timer.isActive()
        progress.set_animation_phase(0.64)
        assert progress._phase == 0.64
    finally:
        progress.close()


def test_stepper_progress_aperture_uses_low_power_timer(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import _StepperProgressAperture

    app = QApplication.instance() or QApplication([])
    progress = _StepperProgressAperture(3)
    progress.show()
    app.processEvents()

    try:
        assert progress._timer.interval() == 800
        assert progress._timer.isActive()
        initial_phase = progress._phase
        progress._timer.timeout.emit()
        assert progress._phase != initial_phase
        progress.hide()
        app.processEvents()
        assert not progress._timer.isActive()
    finally:
        progress.close()


def test_lesson_signal_map_uses_source_ports(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import _LessonSignalMap

    app = QApplication.instance() or QApplication([])
    signal = _LessonSignalMap({"path": 4, "concept": 5, "test": 2, "arch": 4, "dep": 2})
    signal.show()
    app.processEvents()

    try:
        assert signal.accessibleName() == "复盘节点关系图"
        assert signal.uses_source_ports()
        assert signal.uses_black_field_grazing()
        assert signal.uses_black_field_lumen()
        assert not signal.uses_dimensional_source_motion()
        assert not signal.uses_twinkling_star_specks()
        assert not signal.uses_rotating_wire_geometry()
        assert signal.minimumWidth() >= 340
        assert signal.minimumHeight() >= 172
        signal.set_animation_phase(0.37)
        assert signal._phase == 0.37
    finally:
        signal.close()


def test_lesson_signal_map_respects_reduced_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import _LessonSignalMap

    app = QApplication.instance() or QApplication([])
    signal = _LessonSignalMap({"path": 4, "concept": 5, "test": 2, "arch": 4, "dep": 2})
    signal.show()
    app.processEvents()

    try:
        signal.set_animation_phase(0.81)
        assert signal._phase == 0.81
    finally:
        signal.close()


def test_lesson_cockpit_uses_source_nodes(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import (
        _LessonCockpit,
        _LessonSourceNode,
    )

    app = QApplication.instance() or QApplication([])
    spec = LessonSpec(
        id="lesson-cockpit",
        title="把项目入口接入复盘路线",
        part=2,
        concept_refs=["main", "route"],
        status="current",
        estimated_minutes=14,
    )
    detail = LessonDetail(content_md="## 看复盘\n\n把入口和调用路线连起来。")
    cockpit = _LessonCockpit(
        spec,
        detail,
        2,
        checkpoint_roles=["understanding", "transfer"],
    )
    cockpit.show()
    app.processEvents()

    try:
        assert cockpit.accessibleName() == "复盘节点主内容"
        assert cockpit.uses_source_ports()
        assert not cockpit.uses_pixel_title_language()
        assert cockpit._title.property("debriefPixelTitle") is False
        assert cockpit.uses_black_field_lumen()
        assert cockpit.uses_quiet_lesson_workspace()
        assert not cockpit.uses_code_memory_backdrop()
        assert cockpit.uses_quiet_workspace_surface()
        assert not cockpit.uses_compact_route_map()
        assert cockpit.minimumHeight() >= 300
        assert not hasattr(cockpit, "_signal_map")
        assert not hasattr(cockpit, "_objective_runway")
        assert isinstance(cockpit._part_node, _LessonSourceNode)
        assert isinstance(cockpit._duration_node, _LessonSourceNode)
        assert isinstance(cockpit._action_node, _LessonSourceNode)
        assert cockpit._part_node.accessibleName() == "复盘源节点: Part 2 · 项目代码"
        assert cockpit._duration_node.accessibleName() == "复盘源节点: 14 分钟"
        assert cockpit._action_node.accessibleName() == "复盘源节点: 理解 + 迁移"
        assert cockpit._primary_button.text() == "从头学习"
        assert cockpit._primary_button.accessibleName() == "从课程讲解与项目证据开始"
        assert not cockpit._part_node.uses_source_ports()
        assert not cockpit._duration_node.uses_source_ports()
        assert not cockpit._action_node.uses_source_ports()
        assert not cockpit._part_node.uses_black_field_lumen()
        assert "border-radius" not in cockpit._part_node.styleSheet()
    finally:
        cockpit.close()


def test_code_ref_bar_exposes_material_evidence_coordinate(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication

    from debrief.ui import theme
    from debrief.ui.lesson_page import _CodeEvidenceGlyph, _CodeRefBar, _MiddleElideLabel

    app = QApplication.instance() or QApplication([])
    bar = _CodeRefBar(
        "src/debrief/app.py",
        [12, 18],
        "项目入口把用户代码交给复盘流程",
    )
    bar.resize(620, 64)
    bar.show()
    app.processEvents()

    try:
        assert bar.accessibleName() == "打开代码引用: src/debrief/app.py:12"
        assert bar.accessibleDescription() == (
            "代码证据: src/debrief/app.py:12,18; 项目入口把用户代码交给复盘流程"
        )
        assert isinstance(bar._glyph, _CodeEvidenceGlyph)
        assert bar._glyph.uses_source_ports()
        assert bar.uses_source_ports()
        assert bar._glyph.accessibleName() == "代码证据坐标 L12"
        assert bar._line_label.full_text == "src/debrief/app.py"
        assert bar._line_node.text() == "L12,18"
        assert bar._line_node.accessibleName() == "代码证据行号源节点"
        assert f"font-family: {theme.FONT_MONO};" in bar._line_label.styleSheet()
        assert f"font-family: {theme.FONT_MONO};" in bar._line_node.styleSheet()
        assert bar._route_label.text() == "代码证据 → 复盘路线 → 练习"
        assert bar._why_label is not None
        assert isinstance(bar._why_label, _MiddleElideLabel)
        assert bar._why_label.full_text == "项目入口把用户代码交给复盘流程"
        assert bar._why_label.elide_mode == Qt.TextElideMode.ElideRight
        assert bar._why_label.text() == "项目入口把用户代码交给复盘流程"
        assert bar._copy_layout.indexOf(bar._why_label) >= 0
        assert bar.minimumHeight() == 88
        assert "font-size: 12px" in bar._why_label.styleSheet()
        assert round(bar._signal, 2) == 0.16

        opened: list[tuple[str, int]] = []
        bar.clicked.connect(lambda file, line: opened.append((file, line)))
        event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
        bar.keyPressEvent(event)

        assert event.isAccepted()
        assert opened == [("src/debrief/app.py", 12)]
    finally:
        bar.close()


def test_code_ref_bar_keeps_evidence_copy_visible_at_narrow_width(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import _CodeRefBar

    app = QApplication.instance() or QApplication([])
    path = "src/debrief/app/curriculum_controller.py"
    why = "这里把 Agent 轨迹、项目证据与练习状态接回一条复盘路线。"
    bar = _CodeRefBar(path, [180, 212], why)
    bar.resize(760, 88)
    bar.show()
    app.processEvents()

    try:
        assert bar._line_label.text() == path
        assert bar._why_label is not None
        assert bar._why_label.text() == why
        assert bar.minimumHeight() == 88
        assert bar.height() >= 88
    finally:
        bar.close()


def test_code_ref_bar_reduced_motion_sets_focus_feedback_without_animation(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import _CodeRefBar

    app = QApplication.instance() or QApplication([])
    bar = _CodeRefBar("src/debrief/app.py", [12], "入口证据")
    bar.show()
    app.processEvents()

    try:
        bar._set_active_signal(True)

        assert bar._hover_anim is None
        assert round(bar._signal, 2) == 0.78
    finally:
        bar.close()


def test_lesson_page_stepper_advances_with_answer(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    spec = LessonSpec(
        id="lesson-1",
        title="理解项目入口",
        part=2,
        concept_refs=["main", "import"],
        status="current",
    )
    detail = LessonDetail(
        content_md="## 看复盘\n\n把项目入口和调用路径连起来。",
        exercises=[
            Exercise(
                intro="入口函数是什么？",
                code="main()",
                expected_output="main",
                runtime_status="passed",
            )
        ],
    )
    page.show_lesson(spec, detail)
    page.show()
    app.processEvents()

    try:
        assert page._stepper is not None
        assert page._stepper._current == 0
        assert page._scroll.alignment() & Qt.AlignmentFlag.AlignTop
        assert page._scroll.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAsNeeded
        assert page._scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert page._scroll.accessibleName() == "复盘内容滚动区"
        assert page.uses_source_scrollbar()
        assert page.uses_graphite_lesson_canvas()
        assert "rgba(214,232,238,14)" in page._scroll.styleSheet()
        assert "rgba(214,232,238,34)" in page._scroll.styleSheet()
        assert "rgba(255,255,255,18)" not in page._scroll.styleSheet()
        assert "QScrollBar:vertical" in page._scroll.verticalScrollBar().styleSheet()
        assert "rgba(214,232,238,14)" in page._scroll.verticalScrollBar().styleSheet()
        assert "rgba(255,255,255,18)" not in page._scroll.verticalScrollBar().styleSheet()
        assert "#111318" not in page._scroll.styleSheet()
        cockpit = page._v.itemAt(0).widget()
        effect = cockpit.graphicsEffect()
        assert effect is None or effect.opacity() >= 0.42

        page._on_user_submit("lesson-1", 0, "main")
        assert page._stepper._current == 1

        page.apply_grade_indexed(0, "correct", "答对了", "main", "入口已确认")
        assert page._stepper._current == 1
        assert page._exercise_widgets[0]._submit_btn.text() == "完成本关"
        page._exercise_widgets[0]._submit_btn.click()
        assert page._stepper._current == 2
        assert page._stepper._caption.text() == "当前检查点: 归档当前复盘节点"
    finally:
        page.close()


def test_lesson_page_emits_unsubmitted_text_draft_without_advancing(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="lesson-1", title="理解项目入口", status="current"),
        LessonDetail(
            content_md="先阅读真实代码。",
            exercises=[Exercise(type="describe_state", intro="入口在哪里？")],
        ),
    )
    drafts: list[tuple[str, str]] = []
    submissions: list[tuple[str, str]] = []
    page.exercise_draft_changed.connect(
        lambda key, answer: drafts.append((key, answer))
    )
    page.exercise_submitted.connect(
        lambda key, answer: submissions.append((key, answer))
    )
    page.show()
    app.processEvents()

    try:
        widget = page._exercise_widgets[0]
        assert widget._answer_input is not None
        widget._answer_input.setFocus()
        QTest.keyClicks(widget._answer_input, "main")
        QTest.qWait(500)

        assert drafts == [("lesson-1#0", "main")]
        assert submissions == []
        assert page._stepper is not None
        assert page._stepper._current == 0
    finally:
        page.close()


def test_lesson_page_flushes_pending_draft_before_navigation(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="lesson-1", title="理解项目入口", status="current"),
        LessonDetail(
            content_md="先阅读真实代码。",
            exercises=[Exercise(type="describe_state", intro="入口在哪里？")],
        ),
    )
    drafts: list[tuple[str, str]] = []
    page.exercise_draft_changed.connect(
        lambda key, answer: drafts.append((key, answer))
    )
    page.show()
    app.processEvents()

    try:
        widget = page._exercise_widgets[0]
        assert widget._answer_input is not None
        widget._answer_input.setFocus()
        QTest.keyClicks(widget._answer_input, "main")
        page.show_loading("切换课程节点")

        assert drafts == [("lesson-1#0", "main")]
    finally:
        page.close()


def test_lesson_page_emits_unsubmitted_choice_draft(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="lesson-1", title="识别执行顺序", status="current"),
        LessonDetail(
            content_md="先阅读真实代码。",
            exercises=[
                Exercise(
                    type="mcq",
                    intro="哪一个先执行？",
                    options=["A. 配置", "B. 主函数"],
                )
            ],
        ),
    )
    drafts: list[tuple[str, str]] = []
    page.exercise_draft_changed.connect(
        lambda key, answer: drafts.append((key, answer))
    )
    page.show()
    app.processEvents()

    try:
        widget = page._exercise_widgets[0]
        widget._mcq_buttons[1].setChecked(True)
        widget._flush_draft_save()

        assert drafts == [("lesson-1#0", "B")]
    finally:
        page.close()


def test_lesson_page_restores_text_draft_without_skipping_teaching(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="lesson-1", title="理解项目入口", status="current"),
        LessonDetail(
            content_md="先阅读真实代码，再进入检查点。",
            exercises=[
                Exercise(
                    type="describe_state",
                    intro="入口在哪里？",
                    draft_answer="先找 main，再看调用关系",
                )
            ],
        ),
    )
    page.show()
    app.processEvents()

    try:
        widget = page._exercise_widgets[0]
        assert widget._answer_input is not None
        assert widget._answer_input.text() == "先找 main，再看调用关系"
        assert widget._submitted_answer == ""
        assert page._teaching_complete is False
        assert page._teaching_gate is not None
    finally:
        page.close()


def test_lesson_page_restores_choice_draft_without_marking_submission(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="lesson-1", title="识别执行顺序", status="current"),
        LessonDetail(
            content_md="先阅读证据，再选择答案。",
            exercises=[
                Exercise(
                    type="mcq",
                    intro="哪一个先执行？",
                    options=["A. 配置", "B. 主函数"],
                    draft_answer="B",
                )
            ],
        ),
    )
    page.show()
    app.processEvents()

    try:
        widget = page._exercise_widgets[0]
        assert widget._mcq_buttons[1].isChecked()
        assert widget._submitted_answer == ""
        assert page._teaching_complete is False
        assert page._teaching_gate is not None
    finally:
        page.close()


def test_lesson_stage_command_starts_with_teaching_before_current_checkpoint(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.resize(900, 620)
    detail = LessonDetail(
        content_md="\n\n".join(
            f"## 学习阶段 {index}\n这是零基础用户需要读懂的完整解释。" * 4
            for index in range(7)
        ),
        exercises=[Exercise(type="describe_state", intro="程序从哪里开始？")],
    )
    page.show_lesson(LessonSpec(id="lesson-stage", title="程序入口"), detail)
    page.show()
    app.processEvents()

    try:
        attempts: list[str] = []

        def persist_handoff(lesson_id: str) -> None:
            attempts.append(lesson_id)
            if len(attempts) == 1:
                page.show_teaching_save_failure(
                    lesson_id,
                    "讲解仍保留在当前页面，但学习位置没有保存。请重试。",
                )

        page.teaching_completed.connect(persist_handoff)
        bar = page._scroll.verticalScrollBar()
        assert bar.maximum() > 0
        assert bar.value() == 0
        assert page._teaching_gate is not None
        assert page._teaching_gate.isVisibleTo(page._content)
        assert page._teaching_dock is not None
        assert page._teaching_dock.isVisibleTo(page)
        assert page._teaching_dock._continue_button.isVisibleTo(page)
        assert not page._exercise_widgets[0].isVisibleTo(page._content)
        page._cockpit._primary_button.click()
        app.processEvents()
        assert page._paragraph_widgets[0].isVisibleTo(page._content)
        assert not page._exercise_widgets[0].isVisibleTo(page._content)

        page._teaching_dock._continue_button.click()
        app.processEvents()
        assert attempts == ["lesson-stage"]
        assert page._teaching_complete is False
        assert page._teaching_gate.isVisibleTo(page._content)
        assert page._teaching_dock.isVisibleTo(page)
        assert page._teaching_dock._continue_button.text() == "重试保存并继续"
        assert not page._exercise_widgets[0].isVisibleTo(page._content)
        assert page._stepper._current == 0
        assert page._cockpit._primary_button.property("lessonStage") == 0

        page._teaching_dock._continue_button.click()
        app.processEvents()
        assert attempts == ["lesson-stage", "lesson-stage"]
        assert page._teaching_complete is True
        assert not page._teaching_dock.isVisibleTo(page)
        assert page._exercise_widgets[0].isVisibleTo(page._content)
        assert page._exercise_widgets[0].answer_has_focus()
        assert page._stepper._current == 1
        assert page._cockpit._primary_button.property("lessonStage") == 1
    finally:
        page.close()


def test_persisted_teaching_handoff_restores_first_checkpoint(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.resize(900, 620)
    page.show_lesson(
        LessonSpec(id="lesson-resume", title="对象初始化"),
        LessonDetail(
            content_md="## 课程讲解\n对象会在初始化时保存状态。",
            exercises=[Exercise(type="describe_state", intro="对象保存了什么？")],
        ),
        teaching_complete=True,
    )
    page.show()
    app.processEvents()

    try:
        assert page._teaching_complete
        assert page._teaching_gate is not None
        assert not page._teaching_gate.isVisibleTo(page._content)
        assert page._teaching_dock is not None
        assert not page._teaching_dock.isVisibleTo(page)
        assert page._exercise_widgets[0].isVisibleTo(page._content)
        assert page._stepper._current == 1
        assert page._stepper._caption.text() == (
            "当前检查点: 先确认理解，再完成迁移"
        )
        assert page._cockpit._primary_button.text() == "继续当前检查"
        assert page._cockpit._primary_button.accessibleName() == (
            "回到当前尚未完成的检查点"
        )
    finally:
        page.close()


def test_teaching_handoff_dock_stays_compact_in_a_narrow_lesson(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.resize(560, 360)
    page.show_lesson(
        LessonSpec(id="lesson-narrow-handoff", title="理解项目入口"),
        LessonDetail(
            content_md="## 从这里开始\n入口会按顺序调用后续逻辑。" * 12,
            exercises=[Exercise(type="describe_state", intro="入口先做什么？")],
        ),
    )
    page.show()
    app.processEvents()

    try:
        dock = page._teaching_dock
        assert dock is not None
        assert dock.isVisibleTo(page)
        assert dock.height() <= 96
        button_left = dock._continue_button.mapTo(dock, QPoint(0, 0)).x()
        body_right = dock._body_label.mapTo(
            dock,
            dock._body_label.rect().bottomRight(),
        ).x()
        assert body_right < button_left
        assert dock._continue_button.mapTo(
            dock,
            dock._continue_button.rect().bottomRight(),
        ).x() <= dock.contentsRect().right()
    finally:
        page.close()


def test_interrupted_grade_resumes_directly_at_checkpoint_without_false_retry_copy(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.resize(900, 620)
    page.show_lesson(
        LessonSpec(id="lesson-interrupted", title="恢复中断判分"),
        LessonDetail(
            content_md="## 课程讲解\n这段讲解在中断前已经完成。",
            exercises=[
                Exercise(type="describe_state", intro="程序会先执行哪一步？")
            ],
        ),
    )
    page.show()
    app.processEvents()

    try:
        exercise = page._exercise_widgets[0]
        assert not exercise.isVisibleTo(page._content)

        page.show_grade_failure(
            "lesson-interrupted#0",
            "上次待判答案未能从旧课程缓存恢复。请在当前检查点重新作答。",
        )
        app.processEvents()

        assert page._teaching_complete
        assert page._teaching_gate is not None
        assert not page._teaching_gate.isVisibleTo(page._content)
        assert exercise.isVisibleTo(page._content)
        assert exercise._submit_btn.text() == "提交验证"
        assert exercise._submit_btn.accessibleName() == "提交例题答案"
        assert exercise._grade_node.text() == "待作答"
        assert "请在当前检查点重新作答" in exercise._feedback_view.toPlainText()
        assert exercise.answer_has_focus()
    finally:
        page.close()


def test_lesson_primary_action_stays_in_compact_main_viewport(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.resize(790, 333)
    page.show_lesson(
        LessonSpec(id="lesson-first-action", title="变量如何保存项目状态"),
        LessonDetail(
            content_md="## 先看证据\n\n变量会把值留给后续代码。" * 8,
            exercises=[Exercise(type="describe_state", intro="变量保存了什么？")],
        ),
    )
    page.show()
    app.processEvents()

    try:
        button = page._cockpit._primary_button
        button_top = button.mapTo(page._scroll.viewport(), QPoint(0, 0)).y()
        assert page._scroll.verticalScrollBar().value() == 0
        assert button.isVisibleTo(page._scroll.viewport())
        assert 0 <= button_top < page._scroll.viewport().height()
        assert button.text() == "从头学习"
        assert not page._exercise_widgets[0].isVisibleTo(page._content)

        QTest.mouseClick(
            button,
            Qt.MouseButton.LeftButton,
            pos=button.rect().center(),
        )
        app.processEvents()
        assert page._scroll.verticalScrollBar().value() > 0
        stepper_top = page._stepper.mapTo(page._scroll.viewport(), QPoint(0, 0)).y()
        assert page._stepper.isVisibleTo(page._scroll.viewport())
        assert 0 <= stepper_top < page._scroll.viewport().height()
        assert page._stepper._caption.text() == (
            "当前：阅读本节讲解 · 完成后选择“验证”"
        )
        assert page._paragraph_widgets[0].isVisibleTo(page._content)
        assert not page._exercise_widgets[0].hasFocus()

        validate_node = page._stepper._nodes[1]
        QTest.mouseClick(
            validate_node,
            Qt.MouseButton.LeftButton,
            pos=validate_node.rect().center(),
        )
        app.processEvents()
        gate_top = page._teaching_gate.mapTo(
            page._scroll.viewport(),
            QPoint(0, 0),
        ).y()
        assert page._teaching_gate.isVisibleTo(page._scroll.viewport())
        assert 0 <= gate_top < page._scroll.viewport().height()

        QTest.mouseClick(
            page._teaching_gate._start_button,
            Qt.MouseButton.LeftButton,
            pos=page._teaching_gate._start_button.rect().center(),
        )
        app.processEvents()
        assert page._exercise_widgets[0].answer_has_focus()
    finally:
        page.close()


def test_lesson_primary_action_keeps_continue_label_after_wrong_answer(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="lesson-repair-action", title="修复变量判断"),
        LessonDetail(
            exercises=[Exercise(type="describe_state", grade="wrong")],
        ),
    )
    page.show()
    app.processEvents()

    try:
        assert page._cockpit._primary_button.text() == "继续当前检查"
        assert page._cockpit._primary_button.accessibleName() == "回到当前尚未完成的检查点"
    finally:
        page.close()


def test_predict_output_feedback_uses_source_receipt(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui import theme
    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        "预测这段代码的输出。",
        "print('debrief')",
        ex_type="predict_output",
    )
    widget.show()
    app.processEvents()

    try:
        widget.show_feedback("correct", "输出路径已确认", "debrief", "print 会写入 stdout。")

        assert not widget._feedback_view.isVisible()
        assert widget._execution_theatre.isVisible()
        assert widget._execution_theatre.accessibleName() == "关卡代码执行场"
        assert "debrief" in widget._execution_theatre.accessibleDescription()
        assert widget._feedback_view.accessibleName() == "例题反馈复盘"
        assert widget.uses_quiet_practice_trace()
        assert widget.uses_source_feedback_receipt()
        assert "EXPECTED OUTPUT SOURCE" in widget._last_feedback_html
        assert f"bgcolor='{theme.BG_EDITOR}'" in widget._last_feedback_html
        assert "<pre>" not in widget._last_feedback_html
        assert "#020304" not in widget._last_feedback_html
        assert "QScrollBar::handle:vertical:hover" in widget._feedback_view.verticalScrollBar().styleSheet()
    finally:
        widget.close()


def test_lesson_page_forwards_checkpoint_runtime_receipt(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    attempts: list[tuple[str, str, str, int, int]] = []
    started: list[tuple[str, str]] = []
    recorded: list[tuple] = []
    page.exercise_executed.connect(lambda *args: attempts.append(args))
    page.exercise_runtime_started.connect(
        lambda lesson_key, runtime_token: started.append((lesson_key, runtime_token))
    )
    page.exercise_runtime_recorded.connect(lambda *args: recorded.append(args))
    page.show_lesson(
        LessonSpec(id="runtime", title="观察输出"),
        LessonDetail(
            content_md="## 1. 观察\n\n先预测，再验证。",
            exercises=[
                Exercise(
                    type="predict_output",
                    intro="输出什么？",
                    code="print(4)",
                    expected_output="4",
                )
            ],
        ),
    )

    widget = page._exercise_widgets[0]
    page._on_checkpoint_submit("runtime", 0, widget, "3")
    widget._on_runtime_done(0, "4\n", "", 12)

    assert len(started) == 1
    assert started[0][0] == "runtime#0"
    assert started[0][1]
    assert attempts == [("print(4)", "4\n", "", 0, 12)]
    assert recorded == [
        ("runtime#0", "print(4)", "4\n", "", 0, 12, started[0][1])
    ]
    page.close()
    app.processEvents()


def test_runtime_start_save_failure_stops_run_and_answer_submission(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="runtime-save", title="观察输出"),
        LessonDetail(
            content_md="## 1. 观察\n\n先预测，再验证。",
            exercises=[
                Exercise(
                    type="predict_output",
                    intro="输出什么？",
                    code="print(4)",
                    expected_output="4",
                )
            ],
        ),
    )
    widget = page._exercise_widgets[0]
    widget._answer_input.setText("4")
    submitted: list[tuple[str, str]] = []
    starts: list[tuple[str, str]] = []

    def persist_runtime_start(lesson_key: str, runtime_token: str) -> None:
        starts.append((lesson_key, runtime_token))
        if len(starts) == 1:
            page.show_runtime_save_failure(
                lesson_key,
                "运行验证尚未开始：运行状态没有安全保存。请重新运行验证。",
            )

    page.exercise_runtime_started.connect(persist_runtime_start)
    page.exercise_submitted.connect(
        lambda lesson_key, answer: submitted.append((lesson_key, answer))
    )
    widget._on_submit()
    app.processEvents()

    assert len(starts) == 1
    assert starts[0][0] == "runtime-save#0"
    assert submitted == []
    assert widget._runtime_thread is None
    assert widget.runtime_persistence_failed()
    assert widget._submit_btn.text() == "重新运行验证"
    assert widget._answer_input.text() == "4"
    assert "运行准备未保存" in widget._feedback_view.toPlainText()

    widget._on_submit()
    app.processEvents()

    assert len(starts) == 2
    assert submitted == [("runtime-save#0", "4")]
    assert not widget.runtime_persistence_failed()

    widget.request_stop()
    widget.wait(2000)
    page.close()
    app.processEvents()


def test_blocked_checkpoint_registers_runtime_token_before_receipt(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    events: list[tuple[str, str]] = []
    page.exercise_runtime_started.connect(
        lambda lesson_key, token: events.append(("started", f"{lesson_key}:{token}"))
    )
    page.exercise_runtime_recorded.connect(
        lambda lesson_key, *_args: events.append(("recorded", lesson_key))
    )
    page.show_lesson(
        LessonSpec(id="blocked", title="锁状态"),
        LessonDetail(
            content_md="## 1. 观察\n\n先判断，再验证。",
            exercises=[
                Exercise(
                    type="predict_output",
                    intro="输出什么？",
                    code="import threading\nprint(threading.Lock())",
                    expected_output="锁对象",
                )
            ],
        ),
    )

    widget = page._exercise_widgets[0]
    widget._answer_input.setText("锁对象")
    widget._on_submit()
    app.processEvents()

    assert [event[0] for event in events] == ["started", "recorded"]
    assert events[0][1].startswith("blocked#0:")
    assert events[0][1].split(":", 1)[1]
    page.close()
    app.processEvents()


def test_lesson_page_retires_running_checkpoint_until_runtime_settles(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import LessonPage, PredictOutputWidget

    class StubbornRuntimeWidget(PredictOutputWidget):
        def __init__(self) -> None:
            super().__init__("预测输出。", "print(4)", ex_type="predict_output")
            self.running = True
            self.stop_requests = 0

        def isRunning(self) -> bool:  # noqa: N802 - Qt shutdown protocol
            return self.running

        def request_stop(self) -> None:
            self.stop_requests += 1

        def wait(self, _wait_ms: int) -> bool:
            return not self.running

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page._clear()
    runtime = StubbornRuntimeWidget()
    page._v.addWidget(runtime)
    page._exercise_widgets = [runtime]

    page._clear()

    assert runtime.stop_requests == 1
    assert runtime in page._retired_exercise_widgets
    assert runtime.parent() is not None
    assert runtime.isHidden()
    assert page.isRunning()
    assert not page.wait(0)

    runtime.running = False
    runtime.runtime_settled.emit()
    app.processEvents()

    assert runtime not in page._retired_exercise_widgets
    assert runtime.parent() is None
    assert not page.isRunning()
    assert page.wait(0)
    page.close()
    app.processEvents()


def test_lesson_switch_cancels_and_settles_real_checkpoint_worker(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from threading import Event
    import time

    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.engine.exercise_sandbox import ExerciseRunResult
    from debrief.ui import lesson_page as lesson_page_module
    from debrief.ui.lesson_page import LessonPage

    entered = Event()

    def run_until_cancelled(
        _code,
        timeout=5.0,
        stop_event=None,
        language="Python",
    ):
        _ = timeout
        _ = language
        entered.set()
        assert stop_event is not None and stop_event.wait(1.0)
        return ExerciseRunResult(130, "", "练习已取消", 20)

    monkeypatch.setattr(lesson_page_module, "run_exercise_code", run_until_cancelled)
    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    recorded: list[tuple] = []
    invalidated: list[tuple[str, str]] = []
    page.exercise_runtime_recorded.connect(lambda *args: recorded.append(args))
    page.exercise_runtime_invalidated.connect(
        lambda *args: invalidated.append(args)
    )
    page.show_lesson(
        LessonSpec(id="old", title="旧关卡"),
        LessonDetail(exercises=[Exercise(
            type="predict_output",
            intro="输出什么？",
            code="print(4)",
            expected_output="4",
        )]),
    )
    previous = page._exercise_widgets[0]
    page._on_checkpoint_submit("old", 0, previous, "3")
    runtime_token = previous._runtime_token
    previous._start_runtime_validation()
    assert entered.wait(1.0)

    page.show_lesson(
        LessonSpec(id="next", title="下一关"),
        LessonDetail(content_md="## 下一关\n\n继续复盘。"),
    )

    deadline = time.monotonic() + 2.0
    while page._retired_exercise_widgets and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)

    assert previous not in page._retired_exercise_widgets
    assert previous.parent() is None
    assert invalidated == [("old#0", runtime_token)]
    assert recorded == [
        ("old#0", "print(4)", "", "练习已取消", 130, 20, runtime_token)
    ]
    assert not page.isRunning()
    assert page.wait(0)
    page.close()
    app.processEvents()


def test_lesson_page_restores_persisted_runtime_receipt(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="runtime", title="观察输出"),
        LessonDetail(exercises=[Exercise(
            type="predict_output",
            intro="输出什么？",
            code="print(4)",
            expected_output="5",
            user_answer="3",
            grade="wrong",
            feedback="先看真实输出。",
            explanation="本地执行结果是 4。",
            runtime_status="passed",
            runtime_stdout="4",
            runtime_exit_code=0,
            runtime_elapsed_ms=12,
        )]),
    )

    trace = page._exercise_widgets[0]._execution_theatre._trace

    assert trace is not None
    assert trace.validated_result == "4"
    assert trace.runtime_status == "passed"
    assert trace.source_label == "安全沙箱 + 课程模型 + 项目证据"
    page.close()
    app.processEvents()


def test_paragraph_review_command_emits_paragraph(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

    from debrief.ui.lesson_page import _ParagraphReviewCommandButton, _ParagraphWidget

    app = QApplication.instance() or QApplication([])
    paragraph = "## 看复盘\n\n把项目入口和调用路径连起来。"
    host = QWidget()
    layout = QVBoxLayout(host)
    focus_sink = QPushButton("下一项")
    widget = _ParagraphWidget(paragraph)
    layout.addWidget(focus_sink)
    layout.addWidget(widget)
    emitted: list[str] = []
    widget.review_requested.connect(emitted.append)
    widget.resize(520, 150)
    host.resize(520, 220)
    host.show()
    focus_sink.setFocus(Qt.FocusReason.TabFocusReason)
    app.processEvents()

    try:
        assert isinstance(widget._review_btn, _ParagraphReviewCommandButton)
        assert widget._review_btn.text() == "针对这段提问"
        assert widget._review_btn.accessibleName() == "针对这段课程内容提问"
        assert "展开提问框" in widget._review_btn.accessibleDescription()
        assert widget.accessibleName() == "课程讲解片段: 看复盘"
        assert widget.accessibleDescription() == "按 Enter 或空格打开本段答疑输入框"
        assert widget.focusPolicy() == Qt.FocusPolicy.StrongFocus
        assert not widget._review_btn.uses_source_port()
        assert widget._review_btn.uses_unboxed_command_glyph()
        assert widget.uses_hover_reveal_review_command()
        assert not widget._review_btn.isVisible()

        widget.setFocus(Qt.FocusReason.TabFocusReason)
        app.processEvents()
        assert widget._review_btn.isVisible()
        QTest.keyClick(widget, Qt.Key.Key_Return)
        assert emitted == [paragraph]

        widget._review_btn.setFocus(Qt.FocusReason.TabFocusReason)
        app.processEvents()
        widget._sync_review_command()
        assert widget._review_btn.isVisible()

        widget._pointer_seen = False
        widget._hovered = False
        focus_sink.setFocus(Qt.FocusReason.TabFocusReason)
        app.processEvents()
        assert not widget._review_btn.isVisible()
        widget._pointer_seen = True
        widget._hovered = True
        widget._sync_review_command()
        assert widget._review_btn.isVisible()
        assert "message-circle" not in widget._review_btn.styleSheet()
        assert "border-width" not in widget._review_btn.styleSheet()
        assert "#2A2E34" not in widget._review_btn.styleSheet()

        widget._review_btn.click()
        assert emitted == [paragraph, paragraph]
    finally:
        host.close()
        app.processEvents()


def test_paragraph_heading_hides_inline_code_markers(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QLabel

    from debrief.ui.lesson_page import _ParagraphWidget

    app = QApplication.instance() or QApplication([])
    widget = _ParagraphWidget(
        "### `main.py` · 第 5、8、9、10 行\n\n查看真实项目证据。"
    )
    widget.show()
    app.processEvents()

    try:
        labels = [label.text() for label in widget.findChildren(QLabel)]
        assert "main.py · 第 5、8、9、10 行" in labels
        assert all("`" not in label for label in labels)
        assert widget.accessibleName() == (
            "课程讲解片段: main.py · 第 5、8、9、10 行"
        )
    finally:
        widget.close()
        app.processEvents()


def test_paragraph_renders_fenced_code_in_cursor_codex_viewport(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import _LessonCodeBlock, _ParagraphWidget

    app = QApplication.instance() or QApplication([])
    widget = _ParagraphWidget(
        "### 例子 3：覆盖之前的内容\n\n"
        "```python\n"
        "x = 5\n"
        "x = 10\n"
        "```\n\n"
        "> 运行结果：x 最后保存数字 10。"
    )
    widget.resize(760, 360)
    widget.show()
    app.processEvents()

    try:
        assert len(widget._code_blocks) == 1
        code_block = widget.findChild(_LessonCodeBlock)
        assert code_block is not None
        assert code_block._filename == "example.py"
        assert code_block._code_view.toPlainText() == "x = 5\nx = 10"
        assert code_block._code_view.blockCount() == 2
        assert code_block.uses_cursor_codex_lesson_viewport()
        assert "运行结果" in " ".join(label.text() for label in widget._body_labels)
    finally:
        widget.close()
        app.processEvents()


def test_paragraph_keyboard_review_opens_and_focuses_input(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="entry", title="理解项目入口"),
        LessonDetail(
            content_md=(
                "## 从真实代码开始\n\n"
                "先找到项目从哪里启动，再沿调用顺序确认下一步。"
            ),
        ),
    )
    page.resize(920, 760)
    page.show()
    app.processEvents()

    try:
        paragraph = page._paragraph_widgets[0]
        paragraph.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(paragraph, Qt.Key.Key_Return)
        app.processEvents()

        assert paragraph._review_widget is not None
        assert paragraph._review_widget._input.hasFocus()
        assert QApplication.focusWidget() is paragraph._review_widget._input
        assert not paragraph._review_btn.isVisible()
    finally:
        page.close()
        app.processEvents()


def test_lesson_hint_command_uses_unboxed_glyph(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import _LessonHintCommandButton

    app = QApplication.instance() or QApplication([])
    button = _LessonHintCommandButton()
    button.show()
    app.processEvents()

    try:
        assert not button.uses_source_port()
        assert button.uses_unboxed_command_glyph()
        assert button.text() == "卡了? 看提示"
        assert "border: none" in button.styleSheet()
    finally:
        button.close()


def test_lesson_reading_controls_source_ports_do_not_use_round_visual_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/lesson_page.py"
    ).read_text(encoding="utf-8")

    chunks = [
        source[source.index("class _ParagraphReviewCommandButton"):source.index("class _LessonHintCommandButton")],
        source[source.index("class _LessonHintCommandButton"):source.index("class _ParagraphWidget")],
        source[source.index("class _ParagraphWidget"):source.index("class _CodeEvidenceGlyph")],
        source[source.index("class _CodeEvidenceGlyph"):source.index("class _CodeRefBar")],
        source[source.index("class _CodeRefBar"):source.index("class _ExerciseValidationSignal")],
        source[source.index("class _LessonSignalMap"):source.index("class _ArchiveReceiptSignal")],
    ]
    combined = "\n".join(chunks)

    assert "drawRoundedRect" not in combined
    assert "addRoundedRect" not in combined
    assert "bubble" not in combined
    assert "RoundCap" not in combined
    assert "RoundJoin" not in combined
    assert "drawEllipse" not in combined
    assert "drawArc" not in combined
    assert "QRadialGradient" not in combined
    assert "glow" not in combined
    assert "badge" not in combined
    assert "Badge" not in combined
    assert "_line_badge" not in combined
    assert "material" not in source
    assert "Material" not in source
    assert "Dematerialized" not in source
    assert "dematerialized" not in source
    assert "_paint_product_surface" not in source
    assert "product" not in source
    assert "Product" not in source
    assert "border-radius" not in source
    assert "class _SourceFieldFrame" in source
    assert "_paint_source_field_surface" in source
    assert "_paint_source_scan_spine" in source
    assert "edge_alpha=max(4, int(frame_alpha * 0.42))" in source
    assert "alpha=max(5, min(34, int(frame_alpha * 0.74) + signal_alpha // 5))" in source
    assert "signal_alpha // 9" in source
    assert "_lesson_scroll_area_qss" in source
    assert "#111318" not in source
    assert "#1B2026" not in source
    assert "theme.BG_EDITOR" in source
    assert "border-left" not in source
    assert "drawRect(QRectF(rect.left() + 1.2" not in source
    assert "_paint_source_port" in combined
    assert "_paint_signal_pixel" in combined
    assert "uses_source_port" in combined
    assert "追问这一段" not in combined
    assert "继续追问" not in source
    assert "定位用法" not in source
    assert "修复图谱" not in source
    assert "复盘图谱" in source
    assert "沿复盘路线回看证据" in source
    assert "针对这段提问" in combined
    assert "继续复盘" in source


def test_lesson_cockpit_source_nodes_do_not_use_round_or_pill_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/lesson_page.py"
    ).read_text(encoding="utf-8")

    combined = source[
        source.index("class _LessonSignalMap"):
        source.index("class _ArchiveReceiptSignal")
    ]

    for token in (
        "drawRoundedRect",
        "LessonPill",
        "_LessonPill",
        "Pill",
        "pill",
        "drawEllipse",
        "QRadialGradient",
        "glow",
        "orbit",
    ):
        assert token not in combined
    assert "class _LessonSourceNode" in combined
    assert "class _LessonObjectiveRunway" not in combined
    assert "uses_objective_runway" not in combined
    assert "_paint_black_field_grazing" in combined
    assert "uses_black_field_grazing" in combined
    assert "uses_black_field_lumen" in combined
    assert "paint_black_field_lumen" in combined
    assert "uses_dimensional_source_motion" in combined
    assert "uses_twinkling_star_specks" in combined
    assert "uses_rotating_wire_geometry" in combined
    assert "_paint_signal_specks" not in combined
    assert "_paint_wire_prism" not in combined
    assert "paint_twinkling_star_specks" not in combined
    assert "paint_rotating_wire_geometry" not in combined
    assert "drawRect(core)" in combined
    assert "_part_node" in combined
    assert "_duration_node" in combined
    assert "_action_node" in combined


def test_lesson_page_empty_state_uses_path_intake_field(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_empty_state()
    page.resize(820, 520)
    page.show()
    app.processEvents()

    try:
        assert page._empty_path_field is not None
        assert page._empty_path_field.accessibleName() == "课程关卡地图"
        assert page._empty_path_field.uses_source_ports()
        assert page._empty_path_field._signal.accessibleName() == "复盘路线接入信号"
        assert not page._empty_path_field._signal.uses_source_ports()
        assert page._empty_path_field._signal.uses_linear_signal_nodes()
        assert page._empty_path_field._status_node.text() == "课程地图已就绪"
        assert page._empty_path_field._status_node.accessibleName() == "课程地图状态"
        assert page._empty_path_field._title.text() == "选择当前关卡开始学习"
        assert page._empty_path_field._title.property("debriefPixelTitle") is not True
        assert "从左侧选择一个复盘节点" in page._empty_path_field._body.text()
        assert "从左侧选择一个复盘节点" in page._empty_path_field.accessibleDescription()
    finally:
        page.close()


def test_lesson_empty_state_source_ports_do_not_use_round_visual_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/lesson_page.py"
    ).read_text(encoding="utf-8")

    assert '"PROGRESS"' in source
    assert "REPLAY ROUTE" not in source
    assert "KNOWLEDGE PATH" not in source
    assert "QUEST MAP" not in source
    assert "EVIDENCE RESET" not in source
    assert "复盘重点" in source
    assert "本节修复" not in source
    assert "LESSON INTAKE" not in source

    chunks = [
        source[source.index("class _LessonEmptySignal"):source.index("class _LessonEmptyPathField")],
        source[source.index("class _LessonEmptyPathField"):source.index("class _LessonStatePanel")],
        source[source.index("class _LessonStatePanel"):source.index("class LessonPage")],
    ]
    combined = "\n".join(chunks)

    assert "drawRoundedRect" not in combined
    assert "drawEllipse" not in combined
    assert "QRadialGradient" not in combined
    assert "Card" not in combined
    assert "card" not in combined
    assert "badge" not in combined
    assert "Badge" not in combined
    assert "_paint_source_port" not in chunks[0]
    assert "uses_linear_signal_nodes" in chunks[0]
    assert "uses_source_ports" in combined


def test_lesson_page_action_dock_emits_lesson_actions(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage, _LessonCommandButton

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    spec = LessonSpec(
        id="lesson-2",
        title="理解 await",
        part=2,
        concept_refs=["await"],
        status="current",
    )
    detail = LessonDetail(
        content_md="## 看复盘\n\n把等待点和调用结果连起来。",
        exercises=[Exercise(grade="correct")],
    )
    asked: list[str] = []
    completed: list[str] = []
    page.ask_chat.connect(asked.append)
    page.lesson_completed.connect(completed.append)

    page.show_lesson(spec, detail)
    page.show()
    app.processEvents()

    try:
        assert page._action_dock is not None
        assert page._action_dock.accessibleName() == "复盘操作栏"
        assert page._action_dock._ask_btn.text() == "继续复盘"
        assert page._action_dock._next_btn.text() == "归档并继续"
        assert page._action_dock._next_btn.isEnabled()
        assert "检查点 1/1" in page._action_dock._detail.text()
        assert isinstance(page._action_dock._ask_btn, _LessonCommandButton)
        assert page._action_dock._ask_btn.accessibleName() == "继续复盘当前节点证据"
        assert page._action_dock._ask_btn._mode == "ask"
        assert not page._action_dock._ask_btn.uses_source_port()
        assert page._action_dock._ask_btn.uses_unboxed_command_glyph()
        assert not page._action_dock._path.uses_source_ports()
        assert page._action_dock._path.uses_open_signal_nodes()
        assert "message-circle" not in page._action_dock._ask_btn.styleSheet()
        assert "#2A2E34" not in page._action_dock._ask_btn.styleSheet()
        assert "border: 1px solid" not in page._action_dock._ask_btn.styleSheet()
        assert isinstance(page._action_dock._next_btn, _LessonCommandButton)
        assert page._action_dock._next_btn.accessibleName() == "归档当前节点并继续下一节点"
        assert "#FFFFFF" not in page._action_dock._next_btn.styleSheet()
        assert "white" not in page._action_dock._next_btn.styleSheet().lower()

        page._action_dock._ask_btn.click()
        page._action_dock._next_btn.click()

        assert asked == ["lesson-2"]
        assert completed == ["lesson-2"]
    finally:
        page.close()


def test_lesson_archive_action_stays_locked_until_all_checkpoints_pass(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    detail = LessonDetail(exercises=[Exercise(), Exercise()])
    page.show_lesson(LessonSpec(id="lesson-gate", title="验证入口"), detail)

    assert page._action_dock is not None
    assert not page._action_dock._next_btn.isEnabled()
    assert page._action_dock._next_btn.text() == "待验证 2 项"

    page.apply_grade_indexed(0, "correct", "通过", "", "")
    assert not page._action_dock._next_btn.isEnabled()
    assert page._action_dock._next_btn.text() == "待验证 1 项"

    page.apply_grade_indexed(1, "correct", "通过", "", "")
    assert page._action_dock._next_btn.isEnabled()
    assert page._action_dock._next_btn.text() == "归档并继续"
    page.close()
    app.processEvents()


def test_reopened_archived_final_lesson_has_no_dead_completion_action(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    completed: list[str] = []
    page.lesson_completed.connect(completed.append)
    page.show_lesson(
        LessonSpec(
            id="lesson-final",
            title="综合复盘",
            status="completed",
        ),
        LessonDetail(exercises=[Exercise(grade="correct")]),
        course_complete=True,
        has_next=False,
    )

    assert page._action_dock is not None
    assert page._action_dock._next_btn.text() == "课程已完成"
    assert not page._action_dock._next_btn.isEnabled()
    assert "整套课程已经完成" in page._action_dock._detail.text()

    page._update_completion_gate()
    page._action_dock._next_btn.click()

    assert not page._action_dock._next_btn.isEnabled()
    assert completed == []
    page.close()
    app.processEvents()


def test_lesson_shows_only_one_actionable_checkpoint_and_advances_explicitly(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    detail = LessonDetail(exercises=[
        Exercise(checkpoint_role="understanding"),
        Exercise(checkpoint_role="transfer"),
    ])
    page.show_lesson(LessonSpec(id="lesson-sequence", title="顺序验证"), detail)

    assert page._active_exercise_index == 0
    assert page._exercise_widgets[0].isVisibleTo(page._content)
    assert not page._exercise_widgets[1].isVisibleTo(page._content)
    assert not page._action_dock.isVisibleTo(page._content)
    assert page._exercise_widgets[0]._eyebrow.text() == "UNDERSTAND 01 / 02"
    assert page._exercise_widgets[0]._title.text().startswith("理解检查：")
    assert page._exercise_widgets[1]._eyebrow.text() == "TRANSFER 02 / 02"
    assert page._exercise_widgets[1]._title.text().startswith("迁移检查：")

    page.apply_grade_indexed(0, "correct", "第一项通过", "", "")
    assert page._active_exercise_index == 0
    assert page._exercise_widgets[0]._submit_btn.text() == "进入迁移验证"
    page._exercise_widgets[0]._submit_btn.click()

    assert page._active_exercise_index == 1
    assert not page._exercise_widgets[0].isVisibleTo(page._content)
    assert page._exercise_widgets[1].isVisibleTo(page._content)
    assert not page._action_dock.isVisibleTo(page._content)

    page.apply_grade_indexed(1, "correct", "第二项通过", "", "")
    assert page._exercise_widgets[1]._submit_btn.text() == "完成本关"
    page._exercise_widgets[1]._submit_btn.click()

    assert page._active_exercise_index is None
    assert not page._exercise_widgets[1].isVisibleTo(page._content)
    assert page._action_dock.isVisibleTo(page._content)
    assert page._stepper._current == 2
    page.close()
    app.processEvents()


def test_lesson_names_describe_state_checkpoint_from_its_learning_topic(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="lesson-entry", title="程序从哪里开始执行", concept_refs=["entry_point"]),
        LessonDetail(exercises=[Exercise(
            type="describe_state",
            intro="程序从哪里开始，又会怎样处理后面的指令？",
        )]),
    )

    assert page._exercise_widgets[0]._title.text() == "理解检查：说明入口与执行顺序"
    page.close()
    app.processEvents()


def test_lesson_focuses_new_repair_checkpoint_after_refresh(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.resize(900, 620)
    detail = LessonDetail(
        content_md="\n\n".join(
            f"## 第 {index} 段\n这是帮助初学者理解执行顺序的完整说明。" * 3
            for index in range(10)
        ),
        exercises=[
            Exercise(type="describe_state", grade="wrong", user_answer="同时执行"),
            Exercise(type="describe_state", intro="只判断第一条指令", repair_for=0),
        ],
    )
    page.show_lesson(LessonSpec(id="lesson-repair-focus", title="执行顺序"), detail)
    page.show()
    app.processEvents()

    page.focus_active_checkpoint()
    app.processEvents()

    assert page._active_exercise_index == 1
    bar = page._scroll.verticalScrollBar()
    target = page._exercise_widgets[1]
    viewport_top = bar.value()
    viewport_bottom = viewport_top + page._scroll.viewport().height()
    assert viewport_top <= target.y() < viewport_bottom
    assert page._exercise_widgets[1].isVisibleTo(page._content)
    page.close()
    app.processEvents()


def test_lesson_retry_queue_tracks_backend_events_without_polling(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui import theme
    from debrief.ui.lesson_page import LessonPage, _ExerciseRepairQueue

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="lesson-repair", title="修复等待点"),
        LessonDetail(exercises=[Exercise(grade="wrong", feedback="等待点判断错误")]),
    )
    event = {
        "task": "retry",
        "lesson_id": "lesson-repair",
        "title": "正在生成更小的修复题",
        "message": "只保留一个等待行为",
        "model": "deepseek/deepseek-v4-flash",
        "queue": [
            {"state": "done"},
            {"state": "active"},
            {"state": "pending"},
        ],
    }

    page.apply_generation_progress(event)

    queue = page._exercise_widgets[0]._repair_queue
    assert isinstance(queue, _ExerciseRepairQueue)
    assert queue.uses_backend_events_only()
    assert queue._title.text() == "正在生成更小的修复题"
    assert "DeepSeek V4 Flash" in queue._detail.text()
    assert queue._stage_labels[1].styleSheet().find(theme.FG) >= 0

    page.show_retry_failure("连接中断，证据已保留。")
    assert queue._title.text() == "修复题暂未生成"
    assert "证据已保留" in queue._detail.text()
    assert not queue._retry_btn.isHidden()
    retried: list[str] = []
    page.repair_retry_requested.connect(retried.append)
    queue._retry_btn.click()
    assert retried == ["lesson-repair#0"]
    assert not queue._retry_btn.isEnabled()
    page.close()
    app.processEvents()


def test_lesson_page_archive_transition_uses_source_receipt_field(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import LessonDetail, LessonSpec
    from debrief.ui.lesson_page import _ArchiveReceiptField, _ArchiveReceiptSignal, LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    spec = LessonSpec(
        id="lesson-archive",
        title="写回项目记忆",
        part=2,
        concept_refs=["review"],
        status="current",
    )
    detail = LessonDetail(content_md="## 看复盘\n\n把复盘结论写回项目记忆。")
    page.show_lesson(spec, detail)
    page.show_archive_transition()
    page.show()
    app.processEvents()

    try:
        receipt = page._archive_receipt_field
        assert isinstance(receipt, _ArchiveReceiptField)
        assert receipt.accessibleName() == "复盘归档结果"
        assert "项目记忆" in receipt.accessibleDescription()
        assert not receipt.uses_source_ports()
        assert receipt.uses_open_signal_path()
        assert isinstance(receipt._signal, _ArchiveReceiptSignal)
        assert receipt._signal.accessibleName() == "复盘归档写回信号"
        assert not receipt._signal.uses_source_ports()
        assert receipt._signal.uses_open_signal_nodes()
        assert receipt._status_label.text() == "知识路径已写回"
        assert receipt._next_label.text() == "下一节点准备中"
        assert receipt.minimumHeight() == 104
        assert receipt.maximumHeight() == 118
        assert receipt.height() <= 118

        receipt._signal.set_animation_phase(0.42)
        assert receipt._signal._phase == 0.42
    finally:
        page.close()


def test_lesson_page_archive_transition_marks_course_complete(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    spec = LessonSpec(
        id="lesson-final",
        title="完成课程",
        part=4,
        concept_refs=["review"],
        status="current",
    )
    detail = LessonDetail(
        content_md="## 最后一关",
        exercises=[Exercise(grade="correct")],
    )
    page.show_lesson(spec, detail)
    page.show_archive_transition(
        next_label="课程已完成",
        course_complete=True,
        has_next=False,
    )
    page.show()
    app.processEvents()

    try:
        assert page._archive_receipt_field._next_label.text() == "课程已完成"
        assert "课程已完成" in page._archive_receipt_field.accessibleDescription()
        assert page._action_dock._next_btn.text() == "课程已完成"
        assert not page._action_dock._next_btn.isEnabled()
        assert "整套课程" in page._action_dock.accessibleDescription()
    finally:
        page.close()


def test_archive_receipt_signal_respects_reduced_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import _ArchiveReceiptSignal

    app = QApplication.instance() or QApplication([])
    signal = _ArchiveReceiptSignal()
    signal.show()
    app.processEvents()

    try:
        assert not signal._timer.isActive()
        signal.set_animation_phase(0.8)
        assert signal._phase == 0.8
    finally:
        signal.close()


def test_archive_receipt_field_does_not_use_banner_or_card_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/lesson_page.py"
    ).read_text(encoding="utf-8")

    combined = source[
        source.index("class _ArchiveReceiptSignal"):
        source.index("class _LessonArchivePath")
    ]

    for token in (
        "ArchiveBanner",
        "_ArchiveBanner",
        "archive_banner",
        "Banner",
        "banner",
        "Card",
        "card",
        "drawRoundedRect",
        "drawEllipse",
        "QRadialGradient",
        "glow",
        "orbit",
        "Pill",
        "pill",
        "课程归档回写卡",
    ):
        assert token not in combined
    assert "class _ArchiveReceiptField" in combined
    assert "uses_source_ports" in combined


def test_lesson_page_retry_capped_uses_assist_field(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage, _LessonCommandButton

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    spec = LessonSpec(
        id="lesson-3",
        title="理解状态变化",
        part=2,
        concept_refs=["state"],
        status="current",
    )
    detail = LessonDetail(content_md="## 看复盘\n\n变量状态会随执行路径变化。")
    asked: list[str] = []
    page.ask_chat.connect(asked.append)

    page.show_lesson(spec, detail)
    page.show_retry_capped("这块卡了 2 道题了, 让 AI 梳理复盘思路。")
    page.show()
    app.processEvents()

    try:
        assert page._assist_field is not None
        assert page._assist_field.accessibleName() == "卡点证据拆解"
        assert "卡了 2 道题" in page._assist_field._body.text()
        assert page._assist_field._ask_btn.text() == "梳理证据"
        assert isinstance(page._assist_field._ask_btn, _LessonCommandButton)
        assert page._assist_field._ask_btn.accessibleName() == "复盘卡住的题目与证据"
        assert not page._assist_field._ask_btn.uses_source_port()
        assert page._assist_field._ask_btn.uses_unboxed_command_glyph()
        assert not page._assist_field._path.uses_source_ports()
        assert page._assist_field._path.uses_open_signal_nodes()
        assert "#FFFFFF" not in page._assist_field._ask_btn.styleSheet()
        assert "white" not in page._assist_field._ask_btn.styleSheet().lower()

        page.show_retry_capped("新题暂时没有生成成功。")
        assert page._assist_field._body.text() == "新题暂时没有生成成功。"

        page._assist_field._ask_btn.click()
        assert asked == ["lesson-3"]
    finally:
        page.close()


def test_lesson_retry_capped_source_field_has_no_card_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/lesson_page.py"
    ).read_text(encoding="utf-8")

    combined = source[
        source.index("class _LessonAssistPath"):
        source.index("class _LessonEmptySignal")
    ]

    for token in (
        "drawRoundedRect",
        "drawEllipse",
        "QRadialGradient",
        "RoundCap",
        "RoundJoin",
        "glow",
        "orbit",
        "Card",
        "card",
        "Pill",
        "pill",
    ):
        assert token not in combined
    assert "class _LessonAssistField" in combined
    assert "uses_source_ports" in combined

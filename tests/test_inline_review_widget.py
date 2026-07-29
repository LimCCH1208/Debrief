from __future__ import annotations

from pathlib import Path


def test_inline_markdown_uses_explicit_code_font_without_qt_alias() -> None:
    from debrief.ui import theme
    from debrief.ui.inline_review_widget import _mini_md_to_html

    rendered = _mini_md_to_html("读取 `value < limit`")

    assert "<code>" not in rendered
    assert f"font-family:{theme.FONT_MONO}" in rendered
    assert "value &lt; limit" in rendered


def test_inline_markdown_preserves_fenced_python_indentation() -> None:
    from debrief.ui import theme
    from debrief.ui.inline_review_widget import _mini_md_to_html

    rendered = _mini_md_to_html(
        "先判断：\n```python\nif ready:\n    print(\"go\")\n```\n再继续。"
    )

    assert "```" not in rendered
    assert "python<br" not in rendered
    assert f"font-family:{theme.FONT_MONO}" in rendered
    assert "if ready:" in rendered
    assert "&nbsp;&nbsp;&nbsp;&nbsp;print(&quot;go&quot;)" in rendered
    assert "先判断：" in rendered
    assert "再继续。" in rendered


def test_inline_review_widget_question_lifecycle(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.inline_review_widget import (
        InlineReviewWidget,
        _InlineCollapseButton,
        _InlineQuestionSourceSlot,
        _InlineReviewRecoveryField,
        _InlineSubmitButton,
    )

    app = QApplication.instance() or QApplication([])
    widget = InlineReviewWidget()
    submitted: list[str] = []
    cancelled: list[bool] = []
    widget.submitted.connect(submitted.append)
    widget.cancelled.connect(lambda: cancelled.append(True))
    widget.show()
    app.processEvents()

    try:
        assert widget.accessibleName() == "段落复盘线索面板"
        assert isinstance(widget._input_slot, _InlineQuestionSourceSlot)
        assert widget._input_slot.accessibleName() == "段落复盘线索源场"
        assert widget._input_slot.accessibleDescription() == "等待输入段落复盘线索"
        assert isinstance(widget._submit_btn, _InlineSubmitButton)
        assert widget._submit_btn.accessibleName() == "提交段落复盘线索"
        assert widget._submit_btn.text() == "复盘"
        assert "#F1F3F5" not in widget._submit_btn.styleSheet()
        assert "#FFFFFF" not in widget._submit_btn.styleSheet()
        assert "#090A0C" not in widget._submit_btn.styleSheet()
        assert not widget._submit_btn.uses_source_port()
        assert widget._submit_btn.uses_open_command_surface()
        assert widget._submit_btn.uses_trailing_arrow_glyph()
        assert isinstance(widget._cancel_btn, _InlineCollapseButton)
        assert widget._cancel_btn.accessibleName() == "收起段落复盘线索"
        assert "border: 1px solid" not in widget._cancel_btn.styleSheet()
        assert "#30343B" not in widget._cancel_btn.styleSheet()
        assert not widget._cancel_btn.uses_source_port()
        assert widget._cancel_btn.uses_open_command_surface()
        assert widget._cancel_btn.uses_unboxed_command_glyph()
        assert not widget._input_slot.uses_source_ports()
        assert widget._input_slot.uses_linear_signal_nodes()
        assert not widget._input_slot.uses_twinkling_star_specks()
        assert not widget._input_slot.uses_rotating_wire_geometry()
        assert not widget._signal.uses_source_ports()
        assert widget._signal.uses_linear_signal_nodes()
        assert not widget._signal.uses_twinkling_star_specks()
        assert not widget._signal.uses_rotating_wire_geometry()
        assert not widget._signal._path.uses_source_ports()
        assert widget._signal._path.uses_linear_signal_nodes()
        assert not widget._signal._path.uses_twinkling_star_specks()
        assert not widget._signal._path.uses_rotating_wire_geometry()
        assert widget._signal._path._NODES == ("段落", "线索", "复盘")
        assert not widget._recovery_field._path.uses_source_ports()
        assert widget._recovery_field._path.uses_linear_signal_nodes()
        assert not widget._recovery_field.uses_twinkling_star_specks()
        assert not widget._recovery_field.uses_rotating_wire_geometry()
        assert not widget.uses_twinkling_star_specks()
        assert not widget.uses_rotating_wire_geometry()
        assert widget._title.property("debriefPixelTitle") is not True
        assert widget._status_label.text() == "待复盘"
        assert widget._status_label.accessibleName() == "段落复盘线索状态"
        assert widget._input.accessibleName() == "段落复盘线索输入框"
        assert widget._input.placeholderText() == "把复盘线索绑定到这一段"
        assert widget._answer.accessibleName() == "段落短复盘"

        widget._cancel_btn.click()
        assert cancelled == [True]

        widget._on_submit()
        assert submitted == []

        widget._input.setText("这里为什么要 await？")
        widget._on_submit()
        assert submitted == ["这里为什么要 await？"]
        assert widget._status_label.text() == "生成中"
        assert not widget._input.isEnabled()
        assert widget._answer.isVisible()
        assert widget._signal.isVisible()
        assert widget._signal._timer.isActive()
        assert widget._signal._title.text() == "段落证据接入中"
        assert widget._input_slot.accessibleDescription() == "段落复盘线索正在对齐证据"
        assert "复盘线索" in widget._answer_label.text()

        widget.append_chunk("await 会等待协程结果。")
        assert widget._status_label.text() == "复盘中"
        assert widget._signal._mode == "answering"
        assert not widget._recovery_field.isVisible()
        assert "协程结果" in widget._answer.toPlainText()
        assert widget._input_slot.accessibleDescription() == "段落复盘线索正在生成短复盘"

        widget.mark_done("")
        assert widget._status_label.text() == "可复盘"
        assert widget._input.isEnabled()
        assert widget._submit_btn.text() == "继续复盘"
        assert not widget._signal.isVisible()
        assert not widget._input_slot._timer.isActive()
        assert widget._input_slot.accessibleDescription() == "段落复盘线索已有答案"
        assert widget._input.placeholderText() == "继续复盘这一段"

        widget.append_error("网络断开")
        assert widget._status_label.text() == "需重试"
        assert widget._submit_btn.text() == "重试"
        assert not widget._signal.isVisible()
        assert not widget._signal._timer.isActive()
        assert isinstance(widget._recovery_field, _InlineReviewRecoveryField)
        assert widget._recovery_field.isVisible()
        assert widget._recovery_field.accessibleName() == "段落复盘恢复场"
        assert widget._recovery_field._status_node.text() == "复盘中断"
        assert widget._recovery_field._status_node.accessibleName() == "段落复盘恢复状态源节点"
        assert "网络断开" in widget._recovery_field._message.text()
        assert "网络断开" in widget._recovery_field.accessibleDescription()
        assert not widget._answer.isVisible()
        assert widget._input_slot.accessibleDescription() == "段落复盘线索需要重试"
    finally:
        widget.close()


def test_inline_review_source_ports_do_not_use_round_glow_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/inline_review_widget.py"
    ).read_text(encoding="utf-8")

    banned_terms = (
        "drawRoundedRect",
        "drawEllipse",
        "drawArc",
        "QPolygonF",
        "QRadialGradient",
        "RoundCap",
        "RoundJoin",
        "border-radius",
        "glow",
        "orbit",
        "helix",
        "capsule",
        "card",
        "Card",
        "material",
        "Material",
        "pill",
        "Pill",
        "badge",
        "Badge",
        "胶囊",
        "圆环",
        "轨道",
        "追问",
        "QUESTION NODE",
        "ASK",
        "继续问",
        "回答中",
        "回答会",
        "段落复盘回答",
        'self._set_status("失败"',
    )
    for term in banned_terms:
        assert term not in source
    assert "_paint_source_scan_spine" in source
    assert "_paint_source_port" not in source
    assert "paint_twinkling_star_specks" not in source
    assert "paint_rotating_wire_geometry" not in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "REVIEW CUE" in source
    assert "段落复盘线索" in source
    assert "段落复盘提问" not in source
    assert "_paint_open_command_surface" in source
    assert 'return "CUE"' not in source
    assert 'code = "HIDE"' not in source


def test_inline_review_signal_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.inline_review_widget import InlineReviewWidget

    app = QApplication.instance() or QApplication([])
    widget = InlineReviewWidget()
    widget.show()
    app.processEvents()

    try:
        widget._input.setText("这一段是什么意思？")
        widget._on_submit()
        app.processEvents()

        assert widget._signal.isVisible()
        assert not widget._signal._timer.isActive()
        assert widget._signal.accessibleName() == "段落证据信号"
        assert not widget._input_slot._timer.isActive()
    finally:
        widget.close()

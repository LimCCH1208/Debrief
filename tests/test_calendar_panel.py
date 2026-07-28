from __future__ import annotations

from pathlib import Path

from debrief.ui.calendar_panel import _bucket, _calendar_metrics, _metric_source_code


def test_calendar_metrics_summarize_activity() -> None:
    rows = [
        {"d": "2026-07-01", "mc": 0, "sc": 0, "has_summary": False},
        {"d": "2026-07-02", "mc": 8, "sc": 2, "has_summary": True},
        {"d": "2026-07-03", "mc": 30, "sc": 3, "has_summary": False},
    ]

    assert _calendar_metrics(rows) == {
        "active_days": 2,
        "messages": 38,
        "sessions": 5,
        "summary_days": 1,
        "peak_day": "2026-07-03",
        "peak_messages": 30,
    }


def test_calendar_metrics_keep_summary_only_days_visible() -> None:
    assert _calendar_metrics(
        [{"d": "2026-07-03", "mc": 0, "sc": 0, "has_summary": True}]
    ) == {
        "active_days": 1,
        "messages": 0,
        "sessions": 0,
        "summary_days": 1,
        "peak_day": "2026-07-03",
        "peak_messages": 0,
    }


def test_calendar_bucket_boundaries() -> None:
    assert _bucket(0) == 0
    assert _bucket(5) == 1
    assert _bucket(20) == 2
    assert _bucket(50) == 3
    assert _bucket(51) == 4


def test_calendar_metric_source_codes_match_replay_fields() -> None:
    assert _metric_source_code("活跃天数") == "DAY"
    assert _metric_source_code("复盘会话") == "SES"
    assert _metric_source_code("复盘段落") == "SEG"
    assert _metric_source_code("证据片段") == "EVD"
    assert _metric_source_code("已生成总结") == "SUM"
    assert _metric_source_code("未知") == "RPL"


def test_heatmap_grid_fits_compact_width(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import HeatmapView

    app = QApplication.instance() or QApplication([])
    heatmap = HeatmapView()
    heatmap.resize(720, 180)
    heatmap.show()
    app.processEvents()

    try:
        cell, gap, left = heatmap._grid_metrics()
        weeks = heatmap._days_back // 7 + 1
        grid_width = weeks * cell + (weeks - 1) * gap
        assert heatmap.accessibleName() == "复盘轨迹材料账本"
        assert left >= 0
        assert grid_width <= heatmap.width()
    finally:
        heatmap.close()


def test_heatmap_exposes_active_days_as_native_accessible_buttons(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from datetime import date

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAccessible
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import HeatmapView

    app = QApplication.instance() or QApplication([])
    heatmap = HeatmapView()
    heatmap._today = date(2026, 7, 15)
    heatmap.set_activity(
        [
            {"d": "2026-07-02", "mc": 8, "sc": 2, "has_summary": True},
            {"d": "2026-07-03", "mc": 30, "sc": 3, "has_summary": False},
            {"d": "2026-07-04", "mc": 0, "sc": 0, "has_summary": False},
        ]
    )
    heatmap.resize(880, 180)
    heatmap.show()
    app.processEvents()
    opened: list[str] = []
    heatmap.day_clicked.connect(opened.append)

    try:
        interface = QAccessible.queryAccessibleInterface(heatmap)
        children = [interface.child(index) for index in range(interface.childCount())]
        assert [child.text(QAccessible.Text.Name) for child in children] == [
            "2026-07-02 复盘日",
            "2026-07-03 复盘日",
        ]
        assert all(child.role() == QAccessible.Role.Button for child in children)
        assert all(child.state().focusable for child in children)
        assert "8 条证据片段" in children[0].text(QAccessible.Text.Description)
        assert "已生成当日总结" in children[0].text(QAccessible.Text.Description)

        button = heatmap.day_button("2026-07-03")
        assert button is not None
        button.setFocus()
        app.processEvents()
        assert button.hasFocus()
        assert "QPushButton#replayDayAccessButton:focus" in button.styleSheet()
        QTest.keyClick(button, Qt.Key.Key_Space)
        assert opened == ["2026-07-03"]
    finally:
        heatmap.close()


def test_calendar_opens_a_summary_only_replay_day(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from datetime import date

    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import CalendarPanel

    app = QApplication.instance() or QApplication([])
    panel = CalendarPanel()
    panel._heatmap._today = date(2026, 7, 15)
    panel.set_activity(
        [{"d": "2026-07-03", "mc": 0, "sc": 0, "has_summary": True}]
    )
    panel.resize(880, 520)
    panel.show()
    app.processEvents()
    opened: list[str] = []
    panel.day_clicked.connect(opened.append)

    try:
        button = panel._heatmap.day_button("2026-07-03")
        assert button is not None
        button.click()
        assert opened == ["2026-07-03"]
        assert panel._selected_day == "2026-07-03"
        assert panel._day_focus._date.text() == "2026-07-03"
        assert panel._trail_field.isVisible()
        assert panel._active_metric._value.text() == "1"
        assert panel._insight.text().startswith("最近复盘日 2026-07-03")
    finally:
        panel.close()


def test_calendar_panel_updates_replay_signal(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import CalendarPanel

    app = QApplication.instance() or QApplication([])
    panel = CalendarPanel()
    rows = [
        {"d": "2026-07-02", "mc": 8, "sc": 2, "has_summary": True},
        {"d": "2026-07-03", "mc": 30, "sc": 3, "has_summary": False},
    ]
    panel.set_activity(rows)
    opened_days: list[str] = []
    panel.day_clicked.connect(opened_days.append)
    panel.resize(880, 520)
    panel.show()
    app.processEvents()

    try:
        assert panel.accessibleName() == "复盘轨迹页面"
        assert panel.focusPolicy() == Qt.FocusPolicy.StrongFocus
        assert panel.uses_calendar_black_field()
        assert not panel.uses_calendar_motion_accents()
        assert not panel.uses_black_field_lumen()
        assert not panel.uses_twinkling_star_specks()
        assert not panel.uses_rotating_wire_geometry()
        assert panel.uses_pixel_title_language()
        assert panel._pixel_eyebrow.text() == "REPLAY CALENDAR"
        assert panel._title.property("debriefPixelTitle") is not True
        assert panel.uses_quiet_replay_history_workspace()
        assert not panel._ambient_timer.isActive()
        panel.set_animation_phase(0.37)
        assert panel._ambient_phase == 0.37
        assert panel._empty_trail._signal._phase == 0.37
        assert panel._empty_trail.accessibleName() == "复盘轨迹空状态"
        assert panel._empty_trail.focusPolicy() == Qt.FocusPolicy.StrongFocus
        assert "尚无复盘轨迹" in panel._empty_trail.accessibleDescription()
        assert panel._metric_rail.accessibleName() == "复盘摘要索引带"
        assert panel._metric_rail.uses_source_ports()
        assert panel._metric_rail.uses_black_field_lumen()
        assert panel._metric_rail.uses_quiet_replay_history_workspace()
        assert "38 条证据片段" in panel._metric_rail.accessibleDescription()
        assert "5 个复盘段落" in panel._metric_rail.accessibleDescription()
        assert panel._active_metric.uses_source_ports()
        assert panel._active_metric.uses_replay_coordinate()
        assert panel._active_metric.uses_pixel_metric_marker()
        assert panel._active_metric.uses_quiet_replay_history_workspace()
        assert panel._active_metric.accessibleDescription() == "活跃天数: 2"
        assert panel._heatmap.accessibleName() == "复盘轨迹材料账本"
        assert panel._heatmap.uses_source_ports()
        assert not panel._heatmap.uses_black_field_lumen()
        assert not panel._heatmap.uses_twinkling_star_specks()
        assert not panel._heatmap.uses_rotating_wire_geometry()
        assert panel._heatmap.uses_quiet_replay_history_workspace()
        assert panel._heatmap._phase == 0.37
        assert panel._heatmap.accessibleDescription() == "2 个活跃复盘日, 1 个已生成总结"
        assert panel._recent_ledger.accessibleName() == "近期复盘记录带"
        assert panel._recent_ledger.focusPolicy() == Qt.FocusPolicy.StrongFocus
        assert panel._recent_ledger.uses_segment_endpoint_language()
        assert panel._recent_ledger.uses_pixel_dates()
        assert panel._recent_ledger.row_dates() == ["2026-07-03", "2026-07-02"]
        assert panel._recent_ledger.isVisible()
        QTest.mouseClick(
            panel._recent_ledger,
            Qt.MouseButton.LeftButton,
            pos=panel._recent_ledger._row_rect(0).center().toPoint(),
        )
        assert opened_days == ["2026-07-03"]
        panel._recent_ledger.setFocus()
        QTest.keyClick(panel._recent_ledger, Qt.Key.Key_Down)
        QTest.keyClick(panel._recent_ledger, Qt.Key.Key_Return)
        assert opened_days == ["2026-07-03", "2026-07-02"]
        assert panel._active_metric._value.text() == "2"
        assert not panel._empty_trail.isVisible()
        assert panel._trail_field.isVisible()
        assert not panel._empty_tail.isVisible()
        assert panel._metric_rail.isVisible()
        assert panel._trail_field.accessibleName() == "年度复盘轨迹场"
        assert panel._heatmap.geometry().top() - panel._metric_rail.geometry().bottom() <= 24
        assert panel._day_focus.isVisible()
        assert panel._day_focus.accessibleName() == "当前复盘日摘要带"
        assert panel._day_focus.uses_evidence_backed_summary()
        assert panel._day_focus._date.text() == "2026-07-02"
        assert "8 条证据" in panel._day_focus._detail.text()
        assert "连续 0 天" not in panel._streak_label.text()
        assert panel._day_focus.geometry().top() - panel._heatmap.geometry().bottom() <= 20
        assert panel._insight.geometry().top() - panel._day_focus.geometry().bottom() <= 20
    finally:
        panel.close()


def test_calendar_focus_rail_uses_project_evidence_and_opens_selected_day(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import CalendarPanel

    app = QApplication.instance() or QApplication([])
    panel = CalendarPanel()
    panel.set_activity(
        [{"d": "2026-07-03", "mc": 3, "sc": 2, "has_summary": True}],
        concepts=[
            {"id": 1, "name": "build_route", "file_path": "app.py"},
            {"id": 2, "name": "ReplayRoute", "file_path": "routes.py"},
        ],
        evidence_by_day={"2026-07-03": [{"file_path": "/tmp/project/app.py"}]},
        project_name="debrief-core",
    )
    opened: list[str] = []
    panel.day_clicked.connect(opened.append)
    panel.show()
    app.processEvents()

    try:
        assert panel._day_focus._project.text() == "debrief-core"
        assert "1 个相关概念" in panel._day_focus._detail.text()
        assert "总结已生成" in panel._day_focus._detail.text()
        assert panel._heatmap._selected_day == "2026-07-03"
        assert panel._recent_ledger._selected_day == "2026-07-03"
        panel._day_focus._open.click()
        assert opened == ["2026-07-03"]
    finally:
        panel.close()


def test_calendar_panel_skips_identical_activity_refresh(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import CalendarPanel

    app = QApplication.instance() or QApplication([])
    panel = CalendarPanel()
    calls: list[list[dict]] = []
    original = panel._heatmap.set_activity

    def record(rows: list[dict]) -> None:
        calls.append(rows)
        original(rows)

    panel._heatmap.set_activity = record
    rows = [{"d": "2026-07-03", "mc": 3, "sc": 2, "has_summary": True}]
    panel.set_activity(rows, project_name="debrief-core")
    panel.set_activity(rows, project_name="debrief-core")

    try:
        assert len(calls) == 1
    finally:
        panel.close()


def test_calendar_panel_empty_history_uses_replay_trail_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication, QLabel

    from debrief.ui.calendar_panel import CalendarPanel

    app = QApplication.instance() or QApplication([])
    panel = CalendarPanel()
    panel.set_activity([])
    panel.resize(880, 620)
    panel.show()
    app.processEvents()

    try:
        assert panel._empty_trail.isVisible()
        assert not panel._trail_field.isVisible()
        assert panel._recent_ledger.row_dates() == []
        assert not panel._empty_tail.isVisible()
        assert not panel._metric_rail.isVisible()
        assert panel._empty_trail.height() >= 360
        assert panel._empty_trail.accessibleName() == "复盘轨迹空状态"
        assert not panel._empty_trail.uses_black_field_lumen()
        assert panel._empty_trail.uses_quiet_replay_history_workspace()
        assert panel._empty_trail._signal.accessibleName() == "复盘轨迹接入信号"
        assert panel._empty_trail._signal.uses_source_ports()
        assert not panel._empty_trail._signal.uses_black_field_lumen()
        assert not panel._empty_trail._signal.uses_twinkling_star_specks()
        assert not panel._empty_trail._signal.uses_rotating_wire_geometry()
        assert panel._empty_trail._signal.uses_quiet_replay_history_workspace()
        assert not panel._empty_trail._signal._timer.isActive()
        assert panel._empty_trail._title.property("debriefPixelTitle") is not True
        assert panel._active_metric._value.text() == "0"
        assert panel._title.accessibleName() == "复盘轨迹"
        assert panel._empty_trail._title.accessibleName() == "等待第一次复盘轨迹"
        assert panel._empty_trail._body.accessibleName() == "复盘轨迹说明"
        assert "日期、证据线索" in panel._empty_trail._body.text()
        assert panel._insight.text() == "第一次复盘完成后，debrief 会把日期、证据片段和总结状态写入轨迹。"
        labels = [child.text() for child in panel._empty_trail.findChildren(QLabel)]
        assert "从当前项目选择一行代码" in labels
        assert panel._empty_trail._start_replay.text() == "开始第一次代码复盘"
        assert panel._empty_trail._start_replay.minimumHeight() == 48
        assert panel._empty_trail._start_replay.minimumWidth() == 220
        assert panel._empty_trail._start_replay.accessibleDescription() == (
            "打开当前项目的代码证据，选择一行并开始第一次复盘"
        )
        requested: list[bool] = []
        panel.start_replay_requested.connect(lambda: requested.append(True))
        panel._empty_trail._start_replay.click()
        assert requested == [True]
    finally:
        panel.close()


def test_calendar_panel_empty_history_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import CalendarPanel

    app = QApplication.instance() or QApplication([])
    panel = CalendarPanel()
    panel.set_activity([])
    panel.resize(760, 600)
    panel.show()
    app.processEvents()

    try:
        assert panel._empty_trail.isVisible()
        assert not panel._empty_trail._signal._timer.isActive()
        assert not panel._ambient_timer.isActive()
        assert panel._streak_label.text() == ""
    finally:
        panel.close()


def test_day_summary_dialog_exposes_replay_evidence(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import (
        DaySummaryDialog,
        _DaySummaryCloseCommandButton,
        _DaySummaryRegenerateCommandButton,
    )

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    dialog.set_meta(3, 42)
    dialog.set_summary("## 当日复盘\n\n完成了项目入口和测试路径的梳理。")
    dialog.show()
    app.processEvents()

    try:
        assert dialog.accessibleName() == "单日复盘详情"
        assert dialog.uses_pixel_day_title()
        assert dialog._header.text() == "2026-07-03"
        assert dialog._header.accessibleName() == "复盘日期 2026-07-03"
        assert dialog.uses_single_replay_signal_path()
        assert dialog.summary_status() == "已生成"
        assert dialog._day_strip.accessibleName() == "单日复盘证据源线"
        assert not dialog._day_strip.uses_source_ports()
        assert dialog._day_strip.uses_linear_signal_nodes()
        assert not dialog._day_strip.uses_black_field_lumen()
        assert not dialog._day_strip.uses_twinkling_star_specks()
        assert not dialog._day_strip.uses_rotating_wire_geometry()
        assert dialog._day_strip._summary_ready is True
        assert dialog._day_strip.signal_snapshot() == [
            {"label": "证据", "value": "42 条", "ready": True},
            {"label": "复盘段落", "value": "3 段", "ready": True},
            {"label": "总结", "value": "已生成", "ready": True},
        ]
        assert "42 条" in dialog._day_strip.accessibleDescription()
        assert dialog._summary_surface.uses_open_summary_band()
        assert dialog._summary_state.text() == "已生成总结"
        assert isinstance(dialog._regen, _DaySummaryRegenerateCommandButton)
        assert dialog._regen.objectName() == "daySummaryRegenerateButton"
        assert dialog._regen.accessibleName() == "重新生成单日复盘"
        assert not dialog._regen.uses_source_port()
        assert dialog._regen.uses_unboxed_command_glyph()
        assert dialog._regen.uses_open_command_surface()
        assert "refresh-cw" not in dialog._regen.styleSheet()
        assert "border: 1px solid" not in dialog._regen.styleSheet()
        assert "#30343B" not in dialog._regen.styleSheet()
        assert isinstance(dialog._close_btn, _DaySummaryCloseCommandButton)
        assert dialog._close_btn.objectName() == "daySummaryCloseButton"
        assert not dialog._close_btn.uses_source_port()
        assert dialog._close_btn.uses_unboxed_command_glyph()
        assert dialog._close_btn.uses_open_command_surface()
        assert "#F1F3F5" not in dialog._close_btn.styleSheet()
        assert "#FFFFFF" not in dialog._close_btn.styleSheet()
        assert "#090A0C" not in dialog._close_btn.styleSheet()
        assert "##" not in dialog._summary.toPlainText()
        assert "当日复盘" in dialog._summary.toPlainText()
        dialog.resize(660, 440)
        app.processEvents()
        assert dialog._summary_state.geometry().left() > dialog._header.geometry().right()
        assert dialog._close_btn.geometry().right() <= dialog.width() - 30
    finally:
        dialog.close()


def test_day_summary_regenerate_command_emits(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog, _DaySummaryRegenerateCommandButton

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    emitted: list[bool] = []
    dialog._regen.clicked.connect(lambda: emitted.append(True))
    dialog.set_summary("当天完成了代码入口复盘。")
    dialog.show()
    app.processEvents()

    try:
        assert isinstance(dialog._regen, _DaySummaryRegenerateCommandButton)
        assert dialog._regen.isEnabled()

        dialog._regen.click()
        assert emitted == [True]
    finally:
        dialog.close()


def test_day_summary_can_show_local_course_evidence_without_a_model(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-29")
    dialog.set_meta(2, 2)
    dialog.set_evidence_preview([
        {
            "evidence_type": "exercise",
            "content": "lesson-1 · 运行通过\n代码: print('ok')",
            "file_path": "app.py",
            "line": 7,
        },
        {
            "evidence_type": "learning",
            "content": "完成关卡 · lesson-1 · +30 XP",
        },
    ])
    dialog.show()
    app.processEvents()

    try:
        assert dialog._summary_state.text() == "本地证据已保存"
        assert dialog.summary_status() == "本地证据"
        assert dialog._day_strip._mode == "local"
        assert "运行验证 · app.py:7" in dialog._summary.toPlainText()
        assert "学习进度" in dialog._summary.toPlainText()
        assert "完成关卡" in dialog._summary.toPlainText()
        assert not dialog._regen.isEnabled()
    finally:
        dialog.close()


def test_day_summary_dialog_generating_uses_selective_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    dialog.set_meta(2, 18)
    dialog.set_generating()
    dialog.show()
    app.processEvents()

    try:
        assert dialog._summary_state.text() == "正在生成复盘"
        assert dialog.summary_status() == "生成中"
        assert dialog._day_strip._mode == "generating"
        assert dialog._day_strip._timer.isActive()
        assert not dialog._regen.isEnabled()
    finally:
        dialog.close()


def test_day_summary_dialog_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    dialog.set_generating()
    dialog.show()
    app.processEvents()

    try:
        assert dialog._day_strip._mode == "generating"
        assert not dialog._day_strip._timer.isActive()
    finally:
        dialog.close()


def test_day_summary_dialog_error_state_is_text_backed(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog, _DaySummaryRecoveryField

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    dialog.set_meta(3, 42)
    dialog.set_error("模型暂时不可用")
    dialog.show()
    app.processEvents()

    try:
        assert dialog._summary_state.text() == "生成中断"
        assert dialog._header.text() == "2026-07-03"
        assert dialog.uses_pixel_day_title()
        assert dialog._header.isVisible()
        assert dialog._meta.text() == "3 个复盘段落 · 42 条证据片段"
        assert dialog._meta.isVisible()
        assert dialog.summary_status() == "失败"
        assert dialog._day_strip._mode == "error"
        assert not dialog._summary.isVisible()
        assert isinstance(dialog._summary_error_field, _DaySummaryRecoveryField)
        assert dialog._summary_error_field.isVisible()
        assert dialog._summary_error_field.accessibleName() == "单日复盘恢复场"
        assert dialog._summary_error_field.uses_text_backed_recovery()
        assert dialog._day_strip.signal_snapshot()[1] == {
            "label": "模型",
            "value": "连接中断",
            "ready": False,
        }
        assert "模型暂时不可用" in dialog._summary_error_field._message.text()
        assert "模型暂时不可用" in dialog._summary_error_field.accessibleDescription()
        assert dialog._regen.isEnabled()
    finally:
        dialog.close()


def test_calendar_panel_source_ports_do_not_use_round_glow_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/calendar_panel.py"
    ).read_text(encoding="utf-8")

    assert "_paint_replay_scan_spine" in source
    assert "_paint_calendar_black_field" in source
    assert "_paint_calendar_signal_specks" in source
    assert "_paint_calendar_wire_volume" in source
    assert "uses_calendar_black_field" in source
    assert "uses_calendar_motion_accents" in source
    assert "uses_replay_coordinate" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "paint_black_field_lumen" in source
    assert "uses_black_field_lumen" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_quiet_replay_history_workspace" in source
    assert "把每次复盘沉淀为日期、代码证据与学习节奏" in source
    assert 'self.setAccessibleName("复盘轨迹页面")' in source
    assert "把 AI 复盘沉淀成日期、证据片段与学习节奏" not in source
    assert "代码证据 -> 复盘路线 -> 学习轨迹" in source
    assert "完成一次 AI 复盘后" not in source
    assert "#111316" not in source
    assert "#2B3037" not in source

    banned_terms = (
        "drawRoundedRect",
        "drawEllipse",
        "drawArc",
        "QPolygonF",
        "QRadialGradient",
        "RoundCap",
        "RoundJoin",
        "helix",
        "glow",
        "orbit",
        "轨道",
        "capsule",
        "胶囊",
        "圆环",
        "material",
        "Material",
        "radius",
        "border-radius",
        "card",
        "Card",
        "badge",
        "Badge",
        "_paint_product_surface",
        "_paint_material_shell",
        "DaySummaryRecoveryCard",
        "_summary_error_card",
        "恢复卡",
        "recovery card",
        "证据追问",
    )
    for term in banned_terms:
        assert term not in source
    assert "证据线索" in source
    assert "证据片段" in source

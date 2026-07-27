from __future__ import annotations

import time
from pathlib import Path


def test_thinking_indicator_stage_index_tracks_tip_thresholds() -> None:
    from debrief.ui.thinking_indicator import _stage_index_for_elapsed

    stages = ["读证据", "成节点", "出练习"]
    tips = [(0, "read"), (20, "write"), (60, "exercise"), (120, "slow")]

    assert _stage_index_for_elapsed(0, stages, tips) == 0
    assert _stage_index_for_elapsed(19, stages, tips) == 0
    assert _stage_index_for_elapsed(20, stages, tips) == 1
    assert _stage_index_for_elapsed(60, stages, tips) == 2
    assert _stage_index_for_elapsed(180, stages, tips) == 2
    assert _stage_index_for_elapsed(20, [], tips) == 0


def test_thinking_indicator_shows_generation_stage_rail(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)

    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import _PixelLabel
    from debrief.ui.thinking_indicator import ThinkingIndicator, _GenerationSignalCore, _TipSourceField

    app = QApplication.instance() or QApplication([])
    indicator = ThinkingIndicator()
    indicator.start("lesson_detail", start_ts=time.time() - 65)
    indicator.show()
    app.processEvents()

    try:
        assert indicator._stage_rail.accessibleName() == "AI 生成链路"
        assert indicator._title_label.text() == "debrief 正在生成复盘节点"
        assert "复盘节点" in indicator._subtitle_label.text()
        assert indicator._stage_rail._stages == ["读证据", "成节点", "出练习", "校验"]
        assert indicator._stage_rail._active_index == 2
        assert indicator._stage_rail.isHidden()
        assert indicator.uses_source_ports()
        assert indicator.uses_generation_black_field()
        assert indicator.uses_generation_motion_accents()
        assert not indicator.uses_black_field_lumen()
        assert not indicator.uses_twinkling_star_specks()
        assert not indicator.uses_rotating_wire_geometry()
        assert indicator.uses_quiet_generation_workspace()
        assert indicator.uses_quiet_focus_field()
        assert indicator._stage_rail.uses_source_ports()
        assert not indicator._stage_rail.uses_twinkling_star_specks()
        assert not indicator._stage_rail.uses_rotating_wire_geometry()
        assert indicator._title_label.property("debriefPixelTitle") is not True
        assert indicator._dots_label.isHidden()
        assert not indicator._dots_timer.isActive()
        signal_cores = indicator.findChildren(_GenerationSignalCore)
        assert len(signal_cores) == 1
        assert signal_cores[0].accessibleName() == "AI 生成信号核心"
        assert signal_cores[0].uses_source_ports()
        assert not signal_cores[0].uses_black_field_lumen()
        assert not signal_cores[0].uses_twinkling_star_specks()
        assert not signal_cores[0].uses_rotating_wire_geometry()
        tip_fields = indicator.findChildren(_TipSourceField)
        assert len(tip_fields) == 1
        assert tip_fields[0].uses_source_ports()
        assert tip_fields[0].accessibleName() == "AI 生成当前提示"
        pixel_labels = {label.text() for label in indicator.findChildren(_PixelLabel)}
        assert "DEBRIEF PREP" in pixel_labels
    finally:
        indicator.stop()
        indicator.close()


def test_thinking_indicator_queue_tracks_backend_progress(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtWidgets import QApplication

    from debrief.ui.thinking_indicator import ThinkingIndicator, _GenerationSignalCore

    app = QApplication.instance() or QApplication([])
    indicator = ThinkingIndicator()
    indicator.start("lesson_detail", start_ts=time.time() - 4)
    event = {
        "task": "lesson_detail",
        "active_index": 2,
        "title": "Claude Opus 4.6 正在生成节点内容",
        "message": "已接收 1200 字符，正在拼接节点说明、证据引用和练习。",
        "model": "anthropic/claude-opus-4-6",
        "chars": 1200,
        "queue": [
            {"code": "01", "label": "读取证据", "state": "done"},
            {"code": "02", "label": "连接模型", "state": "done"},
            {"code": "03", "label": "生成节点", "state": "active"},
            {"code": "04", "label": "解析缓存", "state": "pending"},
        ],
    }
    indicator.apply_generation_progress(event)
    app.processEvents()

    try:
        signal_core = indicator.findChildren(_GenerationSignalCore)[0]
        assert signal_core.uses_realtime_queue()
        assert signal_core.uses_realtime_queue_motion()
        assert signal_core.uses_backend_event_clock()
        assert not signal_core.uses_black_field_lumen()
        assert signal_core.queue_snapshot()[2] == {
            "code": "03",
            "label": "生成节点",
            "state": "active",
        }
        assert signal_core.queue_event_clock() == {
            "revision": 1,
            "active_code": "03",
            "chars": 1200,
        }
        assert indicator._stage_rail._active_index == 2
        assert indicator._stage_rail._stages == ["读取证据", "连接模型", "生成节点", "解析缓存"]
        assert indicator._stage_rail.isHidden()
        assert indicator.current_generation_progress()["chars"] == 1200
        assert "已接收 1200 字符" in indicator.accessibleDescription()

        next_event = {
            **event,
            "active_index": 3,
            "message": "已完成解析缓存, 正在校验复盘入口。",
            "chars": 1800,
            "queue": [
                {"code": "01", "label": "读取证据", "state": "done"},
                {"code": "02", "label": "连接模型", "state": "done"},
                {"code": "03", "label": "生成节点", "state": "done"},
                {"code": "04", "label": "解析缓存", "state": "active"},
            ],
        }
        indicator.apply_generation_progress(next_event)
        app.processEvents()

        assert signal_core.queue_snapshot()[3] == {
            "code": "04",
            "label": "解析缓存",
            "state": "active",
        }
        assert signal_core.queue_event_clock() == {
            "revision": 2,
            "active_code": "04",
            "chars": 1800,
        }
        assert indicator._stage_rail._active_index == 3
        assert indicator.current_generation_progress()["chars"] == 1800
        assert "校验复盘入口" in indicator.accessibleDescription()
    finally:
        indicator.stop()
        indicator.close()


def test_thinking_indicator_source_ports_do_not_use_round_glow_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/thinking_indicator.py"
    ).read_text(encoding="utf-8")

    banned_terms = (
        "drawRoundedRect",
        "drawEllipse",
        "drawArc",
        "QPolygonF",
        "QRadialGradient",
        "RoundCap",
        "RoundJoin",
        "glow",
        "orbit",
        "轨道",
        "helix",
        "capsule",
        "胶囊",
        "圆环",
        "emoji",
        "_emoji_label",
    )
    for term in banned_terms:
        assert term not in source
    assert "_paint_wire_volume" not in source
    assert "paint_black_field_lumen" not in source
    assert "uses_black_field_lumen" in source
    assert "uses_backend_event_clock" in source
    assert "queue_event_clock" in source
    assert "paint_twinkling_star_specks" not in source
    assert "paint_rotating_wire_geometry" not in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_quiet_focus_field" in source
    assert "debrief 正在编排复盘路线" in source
    assert "debrief 正在生成复盘节点" in source
    assert "正在读取当前节点对应的代码证据" in source
    assert "AI 老师" not in source
    assert "修复图谱" not in source
    assert "正在读本课的概念和你项目里的相关代码" not in source
    assert "这节课内容厚" not in source
    assert "想清楚怎么给反馈" not in source
    assert "在想怎么给你反馈" not in source
    assert "生成讲解" not in source
    assert "写讲解" not in source


def test_thinking_indicator_respects_reduced_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")

    from PySide6.QtWidgets import QApplication

    from debrief.ui.thinking_indicator import ThinkingIndicator

    app = QApplication.instance() or QApplication([])
    indicator = ThinkingIndicator()
    indicator.start("skeleton")
    app.processEvents()

    try:
        assert indicator._stage_rail._stages == ["读项目", "排概念", "成路线", "校验"]
        assert indicator._title_label.text() == "debrief 正在编排复盘路线"
        assert not indicator._dots_timer.isActive()
        assert indicator._elapsed_timer.isActive()
    finally:
        indicator.stop()
        indicator.close()


def test_thinking_indicator_has_truthful_local_source_refresh_state(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtWidgets import QApplication

    from debrief.ui.thinking_indicator import ThinkingIndicator

    app = QApplication.instance() or QApplication([])
    indicator = ThinkingIndicator()
    indicator.start("source_refresh")
    app.processEvents()

    try:
        assert indicator._stage_rail._stages == [
            "读变化", "重建索引", "对齐课程", "恢复进度",
        ]
        assert indicator._title_label.text() == "debrief 正在更新项目证据"
        assert "不会向复盘模型发送请求" in indicator._subtitle_label.text()
        assert "耗时取决于所选模型" not in indicator._subtitle_label.text()
        assert indicator._tip_label.text() == "正在比对本地代码变化..."
    finally:
        indicator.stop()
        indicator.close()


def test_thinking_indicator_animation_phase_syncs_generation_surfaces(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)

    from PySide6.QtWidgets import QApplication

    from debrief.ui.thinking_indicator import ThinkingIndicator

    app = QApplication.instance() or QApplication([])
    indicator = ThinkingIndicator()
    indicator.start("lesson_detail")
    indicator.set_animation_phase(1.42)
    app.processEvents()

    try:
        assert round(indicator._phase, 2) == 0.42
        assert round(indicator._stage_rail._phase, 2) == 0.42
        assert round(indicator._signal_core._phase, 2) == 0.42
    finally:
        indicator.stop()
        indicator.close()

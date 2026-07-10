from __future__ import annotations

from pathlib import Path


def test_debt_insight_banner_generating_uses_selective_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.debt_insight_banner import DebtInsightBanner

    app = QApplication.instance() or QApplication([])
    banner = DebtInsightBanner()
    banner.set_generating()
    banner.show()
    app.processEvents()

    try:
        assert banner.accessibleName() == "知识负债遥测源场 (折叠)"
        assert banner._signal.accessibleName() == "知识负债洞察信号"
        assert banner.uses_source_ports()
        assert banner.uses_debt_telemetry_rail()
        assert banner.uses_twinkling_star_specks()
        assert banner.uses_rotating_wire_geometry()
        assert banner._signal.uses_source_ports()
        assert banner._signal.uses_telemetry_signal_strip()
        assert banner._signal.uses_twinkling_star_specks()
        assert banner._signal.uses_rotating_wire_geometry()
        assert banner._signal._timer.isActive()
    finally:
        banner.close()


def test_debt_insight_banner_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.debt_insight_banner import DebtInsightBanner

    app = QApplication.instance() or QApplication([])
    banner = DebtInsightBanner()
    banner.set_generating()
    banner.show()
    app.processEvents()

    try:
        assert not banner._signal._timer.isActive()
    finally:
        banner.close()


def test_debt_insight_banner_config_uses_link_command(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.debt_insight_banner import DebtInsightBanner, _DebtSettingsCommandButton

    app = QApplication.instance() or QApplication([])
    banner = DebtInsightBanner()
    opened: list[bool] = []
    banner.action_requested.connect(lambda: opened.append(True))
    banner.set_config_missing()
    banner.show()
    app.processEvents()

    try:
        assert banner.accessibleName() == "知识负债遥测源场 (折叠)"
        assert banner._signal._mode == "config"
        assert isinstance(banner._action, _DebtSettingsCommandButton)
        assert banner._action.isVisible()
        assert banner._action.accessibleName() == "打开模型链路设置"
        assert not banner._action.uses_source_port()
        assert banner._action.uses_unboxed_command_glyph()
        assert not banner._action.uses_lucide_glyph()
        assert banner._action.uses_directional_arrow()
        assert banner._signal.uses_open_config_route()
        assert banner.uses_open_config_band()
        assert "SECONDARY_BTN_QSS" not in banner._action.styleSheet()
        assert "settings" not in banner._action.styleSheet()

        banner._action.click()
        assert opened == [True]
    finally:
        banner.close()


def test_debt_insight_banner_expands_summary(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.debt_insight_banner import DebtInsightBanner

    app = QApplication.instance() or QApplication([])
    banner = DebtInsightBanner()
    banner.set_summary("**知识负债 Top 5**\n- async：还没真正理解事件循环", expanded=True)
    banner.show()
    app.processEvents()

    try:
        assert banner.accessibleName() == "知识负债遥测源场 (展开)"
        assert banner._body.isVisible()
        assert "事件循环" in banner._body.text()
    finally:
        banner.close()


def test_debt_insight_banner_source_ports_do_not_use_round_glow_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/debt_insight_banner.py"
    ).read_text(encoding="utf-8")

    assert "drawRoundedRect" not in source
    assert "drawEllipse" not in source
    assert "drawArc" not in source
    assert "QRadialGradient" not in source
    assert "RoundCap" not in source
    assert "RoundJoin" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "helix" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "_paint_telemetry_ticks" in source
    assert "uses_debt_telemetry_rail" in source
    assert "uses_telemetry_signal_strip" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "DebtInsightTelemetryRail" in source
    assert "_paint_source_scan_spine" in source
    assert "复盘优先级" in source
    assert "复盘路线" in source
    assert "debrief 正在读取代码证据" in source
    assert "修复优先级" not in source
    assert "修复路径" not in source
    assert "AI 正在读取代码证据" not in source

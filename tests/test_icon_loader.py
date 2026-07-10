from __future__ import annotations

from pathlib import Path


def test_fallback_icons_render_source_port_glyphs(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.icon_loader import load_pixmap

    app = QApplication.instance() or QApplication([])
    names = [
        "robot",
        "book",
        "message-circle",
        "git-compare",
        "clock-3",
        "settings",
        "refresh-cw",
        "check-circle",
        "hourglass",
        "light-bulb",
    ]

    for name in names:
        pixmap = load_pixmap(name, 24, "#F4F7FA")
        image = pixmap.toImage()
        visible = 0
        for y in range(image.height()):
            for x in range(image.width()):
                if image.pixelColor(x, y).alpha() > 0:
                    visible += 1
        assert visible > 24, name


def test_icon_loader_fallbacks_avoid_round_visual_language() -> None:
    source = Path("src/debrief/ui/icon_loader.py").read_text(encoding="utf-8")

    assert "_source_frame" in source
    assert "FlatCap" in source
    assert "MiterJoin" in source
    assert "drawEllipse" not in source
    assert "drawArc" not in source
    assert "drawRoundedRect" not in source
    assert "RoundCap" not in source
    assert "RoundJoin" not in source
    assert "QRadialGradient" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "轨道" not in source


def test_navigation_lucide_assets_render_from_repository(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.icon_loader import load_pixmap

    app = QApplication.instance() or QApplication([])
    icon_dir = Path("assets/icons")
    names = ["folder-code", "route", "code-xml", "network", "calendar-days"]

    for name in names:
        assert (icon_dir / f"{name}.svg").is_file()
        image = load_pixmap(name, 24, "#F3F1EA").toImage()
        visible = sum(
            image.pixelColor(x, y).alpha() > 0
            for y in range(image.height())
            for x in range(image.width())
        )
        assert visible > 24, name

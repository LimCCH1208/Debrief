from __future__ import annotations

from pathlib import Path


def test_pixel_title_assets_are_bundled() -> None:
    font_dir = Path("assets/fonts")
    assert (font_dir / "ark-pixel-16px-proportional-zh_cn.ttf").stat().st_size > 400_000
    assert "SIL OPEN FONT LICENSE Version 1.1" in (font_dir / "OFL.txt").read_text(encoding="utf-8")


def test_large_cjk_title_uses_readable_interface_face(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QLabel

    from debrief.ui.pixel_title import apply_pixel_title, pixel_font_family

    app = QApplication.instance() or QApplication([])
    label = QLabel("理解异步任务")
    apply_pixel_title(label, 20, accent_light=True)

    try:
        assert pixel_font_family().startswith("Ark Pixel")
        assert label.property("debriefPixelTitle") is False
        assert label.property("debriefInterfaceTitle") is True
        assert not label.font().family().startswith("Ark Pixel")
        assert label.font().hintingPreference() == QFont.HintingPreference.PreferDefaultHinting
        assert label.font().styleStrategy() == QFont.StyleStrategy.PreferAntialias
        assert label.graphicsEffect() is not None
        assert label.graphicsEffect().blurRadius() == 7.0
        assert label.graphicsEffect().offset().x() == 0.0
        assert label.graphicsEffect().offset().y() == 0.0
    finally:
        label.close()


def test_latin_machine_title_keeps_pixel_face(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QLabel

    from debrief.ui.pixel_title import apply_pixel_title

    app = QApplication.instance() or QApplication([])
    label = QLabel("DEBRIEF ROUTE")
    apply_pixel_title(label, 20)

    try:
        assert label.property("debriefPixelTitle") is True
        assert label.property("debriefInterfaceTitle") is False
        assert label.font().family().startswith("Ark Pixel")
        assert label.font().styleStrategy() == QFont.StyleStrategy.NoAntialias
    finally:
        label.close()


def test_compact_cjk_title_uses_readable_interface_face(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QLabel

    from debrief.ui.pixel_title import apply_pixel_title

    app = QApplication.instance() or QApplication([])
    label = QLabel("函数入口")
    apply_pixel_title(label, 14)

    try:
        assert label.property("debriefPixelTitle") is False
        assert label.property("debriefInterfaceTitle") is True
        assert not label.font().family().startswith("Ark Pixel")
        assert label.font().styleStrategy() == QFont.StyleStrategy.PreferAntialias
    finally:
        label.close()

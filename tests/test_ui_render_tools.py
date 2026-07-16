from pathlib import Path


def test_full_scene_renderer_uses_the_production_application_font() -> None:
    source = Path("tools/render_ui_scenes.py").read_text(encoding="utf-8")

    assert 'family = "PingFang SC" if platform.system().lower() == "darwin"' in source
    assert "app.setFont(QFont(family, 10))" in source

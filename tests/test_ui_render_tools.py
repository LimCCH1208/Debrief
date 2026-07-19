from pathlib import Path


def test_full_scene_renderer_uses_the_production_application_font() -> None:
    source = Path("tools/render_ui_scenes.py").read_text(encoding="utf-8")

    assert 'family = "PingFang SC" if platform.system().lower() == "darwin"' in source
    assert "app.setFont(QFont(family, 10))" in source


def test_full_scene_renderer_writes_onboarding_state_to_the_product_data_dir() -> None:
    source = Path("tools/render_ui_scenes.py").read_text(encoding="utf-8")

    assert 'onboarding_flag = user_data_dir() / "onboarding_seen.json"' in source
    assert 'Path(os.environ["APPDATA"]) / "debrief"' not in source


def test_full_scene_renderer_dismisses_beats_through_the_product_lifecycle() -> None:
    source = Path("tools/render_ui_scenes.py").read_text(encoding="utf-8")

    assert source.count("curriculum._beat_overlay.dismiss()") == 2
    assert "curriculum._beat_overlay.hide()" not in source

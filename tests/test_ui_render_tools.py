from pathlib import Path

from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication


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


def test_full_scene_renderer_captures_the_compact_main_lesson_viewport() -> None:
    source = Path("tools/render_ui_scenes.py").read_text(encoding="utf-8")

    assert '"02p-lesson-main-viewport.png", (790, 333)' in source


def test_full_scene_renderer_rejects_nearly_blank_dark_captures() -> None:
    from tools.render_ui_scenes import _capture_luminance_span

    app = QApplication.instance() or QApplication([])
    blank = QPixmap(96, 64)
    blank.fill(QColor(9, 10, 9))
    assert _capture_luminance_span(blank) == 0

    visible = QPixmap(96, 64)
    visible.fill(QColor(9, 10, 9))
    painter = QPainter(visible)
    painter.fillRect(20, 18, 56, 20, QColor(240, 240, 235))
    painter.end()
    app.processEvents()

    assert _capture_luminance_span(visible) >= 200


def test_course_quest_renderer_captures_the_route_without_onboarding_mask() -> None:
    source = Path("tools/render_course_quest_audit.py").read_text(encoding="utf-8")

    assert "from debrief.ui.onboarding_overlay import mark_seen" in source
    assert source.index("mark_seen()") < source.index("view.set_curriculum(curriculum)")

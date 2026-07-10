from __future__ import annotations

from pathlib import Path

from PIL import Image


def test_macos_bundle_uses_repository_app_icon() -> None:
    icon_path = Path("assets/app_icon.png")
    assert icon_path.is_file()

    with Image.open(icon_path) as icon:
        assert icon.format == "PNG"
        assert icon.size == (1024, 1024)

    spec = Path("installer/debrief.spec").read_text(encoding="utf-8")
    assert 'app_icon = PROJECT_ROOT / "assets" / "app_icon.png"' in spec
    assert "icon=str(app_icon)" in spec


def test_macos_bundle_excludes_qt_developer_apps() -> None:
    spec = Path("installer/debrief.spec").read_text(encoding="utf-8")

    assert '"Assistant", "Linguist"' in spec

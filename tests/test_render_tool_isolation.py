from __future__ import annotations

from pathlib import Path


def test_render_tools_never_use_real_user_state_or_keychain() -> None:
    renderers = sorted(Path("tools").glob("render_*.py"))

    assert renderers
    for renderer in renderers:
        source = renderer.read_text(encoding="utf-8")
        assert "DEBRIEF_DATA_DIR" in source, renderer
        assert 'os.environ.setdefault("DEBRIEF_USE_KEYCHAIN", "0")' in source, renderer

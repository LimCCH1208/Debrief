from __future__ import annotations

from pathlib import Path

from PIL import Image

from debrief.engine import agent_icons


def test_agent_icon_cache_uses_source_aperture_codes(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path))

    expected_codes = {
        "claude_code": "CC",
        "cursor": "CR",
        "codex": "CX",
        "hermes": "HM",
        "vscode": "VS",
    }
    for agent_id, code in expected_codes.items():
        assert agent_icons.AGENT_BRAND[agent_id]["display_text"] == code

    paths = agent_icons.ensure_all_icons(force=True)
    assert set(paths) == set(expected_codes)

    for agent_id, path in paths.items():
        assert path.exists(), agent_id
        img = Image.open(path).convert("RGBA")
        assert img.size == (256, 256)

        center = img.crop((92, 92, 164, 164))
        label = img.crop((196, 42, 246, 82))
        assert _visible_pixels(center) > 80, agent_id
        assert _visible_pixels(label) > 40, agent_id


def test_agent_icon_fallbacks_use_hard_source_lattice() -> None:
    source = Path("src/debrief/engine/agent_icons.py").read_text(encoding="utf-8")

    assert "_draw_pil_sigil" in source
    assert "冷白协议色" in source
    assert "d.rectangle" in source
    assert "d.line" in source
    assert "d.ellipse" not in source
    assert "d.arc" not in source
    assert "rounded_rectangle" not in source


def _visible_pixels(img: Image.Image) -> int:
    return sum(1 for alpha in img.tobytes()[3::4] if alpha > 80)

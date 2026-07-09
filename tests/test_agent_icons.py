from __future__ import annotations

from pathlib import Path

from PIL import Image

from debrief.engine import agent_icons
from debrief.engine.agent_profiles import profile_for_agent


def test_agent_icon_cache_uses_official_assets_then_source_aperture_codes(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path))

    expected_codes = {
        "claude_code": "CC",
        "cursor": "CR",
        "codex": "CX",
        "hermes": "HM",
        "vscode": "VS",
        "qoder": "QD",
        "zcode": "ZC",
        "openclaw": "OC",
        "trae": "TR",
        "zed": "ZD",
        "augment": "AG",
        "void": "VD",
        "pearai": "PA",
        "continue": "CT",
        "cline": "CL",
        "roo_code": "RC",
        "aider": "AD",
        "opencode": "OP",
        "gemini_cli": "GC",
        "crush": "CS",
        "github_copilot": "GH",
        "kiro": "KR",
        "tabnine": "TN",
        "devin": "DV",
        "jules": "JL",
        "replit_agent": "RA",
    }
    for agent_id, code in expected_codes.items():
        assert agent_icons.AGENT_BRAND[agent_id]["display_text"] == code

    paths = agent_icons.ensure_all_icons(force=True)
    assert set(expected_codes).issubset(paths)

    official_asset_ids = {"claude_code", "codex"}
    for agent_id in expected_codes:
        path = paths[agent_id]
        assert path.exists(), agent_id
        img = Image.open(path).convert("RGBA")
        assert img.size == (256, 256)

        if agent_id in official_asset_ids:
            assert _visible_pixels(img.crop((36, 36, 220, 220))) > 3000, agent_id
            continue

        center = img.crop((92, 92, 164, 164))
        label = img.crop((196, 42, 246, 82))
        assert _visible_pixels(center) > 80, agent_id
        assert _visible_pixels(label) > 40, agent_id
        assert _opaque_pixels(img.crop((58, 58, 198, 198))) > 12000, agent_id


def test_unknown_agent_profile_generates_cache_icon(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path))

    profile = profile_for_agent("super-agent-os")
    assert profile.id == "super_agent_os"
    assert profile.name == "Super Agent OS"
    assert profile.code == "SA"
    assert profile.accent.startswith("#")
    assert profile.family == "agent"
    assert profile.blurb == "任务代理记忆"

    path = agent_icons.ensure_icon("super-agent-os", force=True)
    assert path.name == "super_agent_os.png"
    assert path.exists()
    img = Image.open(path).convert("RGBA")
    assert img.size == (256, 256)
    assert _visible_pixels(img.crop((92, 92, 164, 164))) > 80


def test_agent_profile_aliases_cover_more_ai_development_tools() -> None:
    assert profile_for_agent("qoder").code == "QD"
    assert profile_for_agent("z-code").id == "zcode"
    assert profile_for_agent("open-claw").name == "OpenClaw"
    assert profile_for_agent("trae-ai").blurb == "AI IDE 开发轨迹"
    assert profile_for_agent("zed-ai").family == "ide"
    assert profile_for_agent("augment-code").code == "AG"
    assert profile_for_agent("void-ai").family == "ide"
    assert profile_for_agent("pear-ai").id == "pearai"
    assert profile_for_agent("open-code").family == "terminal"
    assert profile_for_agent("gemini-cli").family == "terminal"
    assert profile_for_agent("devin-ai").family == "agent"
    assert profile_for_agent("jules-ai").code == "JL"
    assert profile_for_agent("replit").id == "replit_agent"
    assert profile_for_agent("unknown-protocol").family == "generic"


def test_agent_icon_fallbacks_use_hard_source_lattice() -> None:
    source = Path("src/debrief/engine/agent_icons.py").read_text(encoding="utf-8")

    assert "_draw_pil_sigil" in source
    assert "冷白协议色" in source
    assert '"QD"' in source
    assert '"OC"' in source
    assert '"AD"' in source
    assert '"ZD"' in source
    assert '"GC"' in source
    assert '"RA"' in source
    assert "d.rectangle" in source
    assert "d.line" in source
    assert "d.ellipse" not in source
    assert "d.arc" not in source
    assert "rounded_rectangle" not in source


def _visible_pixels(img: Image.Image) -> int:
    return sum(1 for alpha in img.tobytes()[3::4] if alpha > 80)


def _opaque_pixels(img: Image.Image) -> int:
    return sum(1 for alpha in img.tobytes()[3::4] if alpha > 220)

from __future__ import annotations

from pathlib import Path

from PIL import Image

from debrief.engine import agent_icons
from debrief.engine.agent_profiles import profile_for_agent


def test_local_agent_icon_paths_expand_the_user_home(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    icon = home / ".agent" / "icon.png"
    icon.parent.mkdir(parents=True)
    Image.new("RGBA", (32, 32), (80, 140, 220, 255)).save(icon)
    monkeypatch.setenv("HOME", str(home))

    loaded = agent_icons._try_load_local(["~/.agent/icon.png"])

    assert loaded is not None
    assert loaded.size == (256, 256)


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
        "antigravity": "AN",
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
        "junie": "JN",
        "amp": "AM",
        "amazon_q": "AQ",
        "sourcegraph_cody": "CY",
        "openhands": "OH",
        "factory_droid": "FD",
        "codebuff": "CB",
        "tabby": "TB",
        "supermaven": "SM",
        "blackbox": "BX",
        "bolt": "BT",
        "lovable": "LV",
        "v0": "V0",
        "tabnine": "TN",
        "devin": "DV",
        "jules": "JL",
        "replit_agent": "RA",
    }
    for agent_id, code in expected_codes.items():
        assert agent_icons.AGENT_BRAND[agent_id]["display_text"] == code

    paths = agent_icons.ensure_all_icons(force=True)
    assert set(expected_codes).issubset(paths)

    official_asset_ids = {
        "claude_code",
        "codex",
        "cursor",
        "hermes",
        "vscode",
        "qoder",
        "zcode",
        "trae",
        "antigravity",
        "windsurf",
        "zed",
        "augment",
        "void",
        "pearai",
        "continue",
        "cline",
        "roo_code",
        "opencode",
        "gemini_cli",
        "github_copilot",
        "kiro",
        "amp",
        "factory_droid",
        "supermaven",
        "blackbox",
        "bolt",
        "lovable",
        "v0",
        "tabnine",
        "devin",
        "jules",
        "replit_agent",
    }
    for agent_id in expected_codes:
        path = paths[agent_id]
        assert path.exists(), agent_id
        img = Image.open(path).convert("RGBA")
        assert img.size == (256, 256)

        if agent_id in official_asset_ids:
            assert _visible_pixels(img.crop((36, 36, 220, 220))) > 3000, agent_id
            continue

        center = img.crop((58, 72, 198, 184))
        assert _visible_pixels(center) > 1200, agent_id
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
    assert _visible_pixels(img.crop((58, 72, 198, 184))) > 1200


def test_dark_agent_assets_preserve_brand_carriers_where_needed() -> None:
    """Dark-field logos keep their original carrier when cutouts would erase identity."""
    assets = Path("assets/agents")

    qoder = Image.open(assets / "qoder.png").convert("RGBA")
    assert qoder.getpixel((8, 8))[3] > 220
    assert _dark_pixels(qoder) > 30000
    assert _light_pixels(qoder) > 6000

    roo = Image.open(assets / "roo_code.png").convert("RGBA")
    assert roo.getpixel((8, 8))[3] > 220
    assert _dark_pixels(roo) > 30000
    assert _light_pixels(roo) > 5000

    hermes = Image.open(assets / "hermes.png").convert("RGBA")
    assert hermes.getpixel((24, 24))[3] > 120
    assert _dark_pixels(hermes) > 5000
    assert _light_pixels(hermes) > 12000

    void = Image.open(assets / "void.png").convert("RGBA")
    assert void.getpixel((128, 24))[3] > 220
    assert _light_pixels(void) > 14000
    assert _dark_pixels(void) > 3000

    zcode = Image.open(assets / "zcode.png").convert("RGBA")
    assert zcode.getpixel((8, 8))[3] == 0
    assert _visible_pixels(zcode.crop((34, 34, 222, 222))) > 9000


def test_agent_profile_aliases_cover_more_ai_development_tools() -> None:
    assert profile_for_agent("qoder").code == "QD"
    assert profile_for_agent("qorder").id == "qoder"
    assert profile_for_agent("z-code").id == "zcode"
    assert profile_for_agent("open-claw").name == "OpenClaw"
    assert profile_for_agent("trae-ai").blurb == "AI IDE 开发轨迹"
    assert profile_for_agent("google-antigravity").id == "antigravity"
    assert profile_for_agent("zed-ai").family == "ide"
    assert profile_for_agent("augment-code").code == "AG"
    assert profile_for_agent("void-ai").family == "ide"
    assert profile_for_agent("pear-ai").id == "pearai"
    assert profile_for_agent("open-code").family == "terminal"
    assert profile_for_agent("gemini-cli").family == "terminal"
    assert profile_for_agent("devin-ai").family == "agent"
    assert profile_for_agent("jules-ai").code == "JL"
    assert profile_for_agent("replit").id == "replit_agent"
    assert profile_for_agent("jetbrains-junie").id == "junie"
    assert profile_for_agent("sourcegraph-amp").family == "terminal"
    assert profile_for_agent("amazon-q-cli").id == "amazon_q"
    assert profile_for_agent("cody").id == "sourcegraph_cody"
    assert profile_for_agent("open-devin").id == "openhands"
    assert profile_for_agent("factory").id == "factory_droid"
    assert profile_for_agent("code-buff").id == "codebuff"
    assert profile_for_agent("tabby-ai").family == "assistant"
    assert profile_for_agent("super-maven").id == "supermaven"
    assert profile_for_agent("blackbox-ai").id == "blackbox"
    assert profile_for_agent("bolt-new").family == "web"
    assert profile_for_agent("lovable-ai").id == "lovable"
    assert profile_for_agent("vercel-v0").id == "v0"
    assert profile_for_agent("unknown-protocol").family == "generic"


def test_agent_icon_fallbacks_use_hard_source_lattice() -> None:
    source = Path("src/debrief/engine/agent_icons.py").read_text(encoding="utf-8")

    assert "像素名称牌" in source
    assert "不主观重绘品牌图形" in source
    assert '"QD"' in source
    assert '"AN"' in source
    assert '"OC"' in source
    assert '"OH"' in source
    assert '"AD"' in source
    assert '"ZD"' in source
    assert '"AQ"' in source
    assert '"CY"' in source
    assert '"BT"' in source
    assert '"GC"' in source
    assert '"RA"' in source
    assert "d.rectangle" in source
    assert "d.line" in source
    letter_icon_body = source.split("def _make_letter_icon", 1)[1].split("def _try_load_local", 1)[0]
    assert "_draw_pil_sigil(" not in letter_icon_body
    assert "d.ellipse" not in source
    assert "d.arc" not in source
    assert "rounded_rectangle" not in source


def _visible_pixels(img: Image.Image) -> int:
    return sum(1 for alpha in img.tobytes()[3::4] if alpha > 80)


def _opaque_pixels(img: Image.Image) -> int:
    return sum(1 for alpha in img.tobytes()[3::4] if alpha > 220)


def _dark_pixels(img: Image.Image) -> int:
    rgba = img.tobytes()
    return sum(
        1
        for r, g, b, a in zip(rgba[0::4], rgba[1::4], rgba[2::4], rgba[3::4])
        if a > 80 and (r + g + b) / 3 < 80
    )


def _light_pixels(img: Image.Image) -> int:
    rgba = img.tobytes()
    return sum(
        1
        for r, g, b, a in zip(rgba[0::4], rgba[1::4], rgba[2::4], rgba[3::4])
        if a > 80 and (r + g + b) / 3 > 170
    )

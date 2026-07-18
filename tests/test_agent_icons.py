from __future__ import annotations

import plistlib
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


def test_agent_icon_cache_uses_installed_icon_then_pixel_title(monkeypatch, tmp_path) -> None:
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

    for spec in agent_icons.AGENT_BRAND.values():
        monkeypatch.setitem(spec, "local_paths", [])
    installed_icon = tmp_path / "cursor.png"
    Image.new("RGBA", (64, 64), (30, 120, 220, 255)).save(installed_icon)
    monkeypatch.setitem(agent_icons.AGENT_BRAND["cursor"], "local_paths", [str(installed_icon)])

    paths = agent_icons.ensure_all_icons(force=True)
    assert set(expected_codes).issubset(paths)

    for agent_id in expected_codes:
        path = paths[agent_id]
        assert path.exists(), agent_id
        img = Image.open(path).convert("RGBA")
        assert img.size == (256, 256)

        if agent_id == "cursor":
            assert path.name == "cursor-official.png"
            assert img.getpixel((128, 128)) == (30, 120, 220, 255)
            continue

        assert path.name == f"{agent_id}-fallback.png"
        assert agent_icons.is_fallback_icon_path(path)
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
    assert path.name == "super_agent_os-fallback.png"
    assert path.exists()
    img = Image.open(path).convert("RGBA")
    assert img.size == (256, 256)
    assert _visible_pixels(img.crop((58, 72, 198, 184))) > 1200


def test_macos_app_icon_uses_bundle_metadata(tmp_path) -> None:
    profile = profile_for_agent("cursor")
    bundle = tmp_path / "Cursor.app"
    resources = bundle / "Contents" / "Resources"
    resources.mkdir(parents=True)
    with (bundle / "Contents" / "Info.plist").open("wb") as handle:
        plistlib.dump({"CFBundleIconFile": "BrandIcon"}, handle)
    icon = resources / "BrandIcon.icns"
    icon.touch()

    candidates = agent_icons._macos_bundle_icon_candidates(bundle, profile)

    assert candidates[0] == str(icon)


def test_public_bundle_does_not_ship_provider_brand_images() -> None:
    spec = Path("installer/debrief.spec").read_text(encoding="utf-8")
    policy = Path("THIRD_PARTY_ASSETS.md").read_text(encoding="utf-8")

    assert "assets/agents" not in spec
    assert "does not distribute third-party Agent logos" in policy
    assert "provider-neutral pixel title" in policy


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

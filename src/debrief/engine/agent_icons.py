"""每家 agent 的来源图标解析。

UI 现在不再把第三方品牌 logo 当作入口主视觉。Agent 在 debrief 里
统一呈现为「来源协议节点」: 黑底、冷白线框、点阵和极简 sigil。
这样用户看到的是 debrief 自己的复盘系统, 而不是一排外部产品 badge。

Cache 到平台数据目录/debrief/agent-icons/<id>.png, 第二次启动直接命中。
"""
from __future__ import annotations

import math
import os
import platform
from pathlib import Path

from .agent_profiles import AgentProfile, all_known_profiles, profile_for_agent


def _appdata_root() -> Path:
    override = os.environ.get("DEBRIEF_DATA_DIR")
    if override:
        return Path(override).expanduser()
    system = platform.system().lower()
    if system == "darwin":
        return Path.home() / "Library" / "Application Support" / "debrief"
    if system == "windows":
        return Path(os.environ.get("APPDATA") or Path.home()) / "debrief"
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "debrief"


def cache_dir() -> Path:
    d = _appdata_root() / "agent-icons"
    d.mkdir(parents=True, exist_ok=True)
    return d


# 项目内 assets/agents/ 目录 (打包后 PyInstaller 会拷过去, frozen 时走 _MEIPASS)
def _bundled_asset(filename: str) -> str | None:
    import sys
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = Path(base) / "assets" / "agents" / filename
        if p.exists():
            return str(p)
    # 开发模式 (src/debrief/engine/ → 往上两级到 repo 根)
    p = Path(__file__).resolve().parent.parent.parent.parent / "assets" / "agents" / filename
    if p.exists():
        return str(p)
    return None


def _local_paths_for(profile: AgentProfile) -> list[str | None]:
    return [_bundled_asset(filename) for filename in profile.asset_names] + list(profile.local_paths)


def _brand_spec(profile: AgentProfile) -> dict[str, object]:
    # 冷白协议色来自共享 profile, 图标缓存只负责把它转译成 source aperture.
    return {
        "name": profile.name,
        "color": profile.color_rgb,
        "display_text": profile.code,
        "local_paths": _local_paths_for(profile),
    }


# local_paths 第 1 项是项目内 assets/agents/ 官方 logo (最高优先); 后面才走机器路径.
# 现在即使没有本地 logo, profile 也会生成 debrief 自己的来源协议图标.
AGENT_BRAND = {profile.id: _brand_spec(profile) for profile in all_known_profiles()}


def _load_bold_font(font_size: int):
    """统一加载粗体字体, 找不到走 default."""
    from PIL import ImageFont
    for cand in [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/PingFang.ttc",
    ]:
        if Path(cand).exists():
            try:
                return ImageFont.truetype(cand, font_size)
            except Exception:
                continue
    return ImageFont.load_default()


def _draw_pil_sigil(d, code: str, cx: int, cy: int, unit: float) -> None:
    """Draw the same provider-neutral line language used by AgentDiscoveryView."""
    hot = (206, 208, 210, 255)
    dim = (122, 123, 124, 255)
    ghost = (70, 71, 72, 255)
    width = max(1, int(unit * 0.095))

    def pt(x: float, y: float) -> tuple[int, int]:
        return (int(round(cx + x * unit)), int(round(cy + y * unit)))

    def pixel(x: float, y: float, size: float, fill=hot) -> None:
        px, py = pt(x, y)
        half = max(1, int(round(size * unit / 2)))
        d.rectangle([(px - half, py - half), (px + half, py + half)], fill=fill)

    def polyline(points: list[tuple[float, float]], fill=hot, line_width: int | None = None) -> None:
        d.line([pt(x, y) for x, y in points], fill=fill, width=line_width or width)

    if code == "CC":
        nodes = [(-0.72, -0.58), (0.16, -0.68), (0.76, -0.10), (0.34, 0.62), (-0.70, 0.42)]
        for node in nodes:
            polyline([(0, 0), node], dim, max(1, width))
        for a, b in zip(nodes, nodes[1:]):
            polyline([a, b], ghost, max(1, width))
        polyline([(-0.30, 0), (0.30, 0)])
        polyline([(0, -0.28), (0, 0.28)])
        for index, node in enumerate(nodes):
            pixel(*node, 0.18 if index == 1 else 0.13, hot if index == 1 else dim)
        pixel(0, 0, 0.16, hot)
        return

    if code == "CX":
        prism = [(0, -1.0), (0.96, -0.10), (0.54, 0.92), (-0.54, 0.92), (-0.96, -0.10), (0, -1.0)]
        polyline(prism)
        for anchor in ((0, -1.0), (0.96, -0.10), (-0.96, -0.10), (0, 0.88)):
            polyline([anchor, (0, 0.25)], dim, max(1, width))
        polyline([(-0.50, -0.52), (0.50, -0.52)], ghost, max(1, width))
        polyline([(-0.68, 0.27), (0.68, 0.27)], ghost, max(1, width))
        polyline([(-0.32, -0.06), (-0.08, 0.18), (-0.32, 0.42)])
        polyline([(0.16, 0.42), (0.44, -0.08)])
        return

    if code == "CR":
        polyline([(-0.82, -1.0), (1.06, -0.06), (0.15, 0.13), (0.52, 1.02), (-0.18, 0.71), (-0.82, -1.0)])
        polyline([(0.04, 0.28), (0.90, 1.08)], dim, max(1, width))
        polyline([(-0.50, -0.37), (0.32, -0.12)], dim, max(1, width))
        polyline([(-1.02, 0.76), (-0.28, 0.58), (0.42, 0.76), (0.96, 0.50)], ghost, max(1, width))
        polyline([(1.02, 0.15), (1.02, 0.82)])
        return

    if code == "VS":
        polyline([(-1.0, 0), (-0.25, -0.82)])
        polyline([(-1.0, 0), (-0.25, 0.82)])
        polyline([(-0.25, -0.82), (0.92, -0.42)])
        polyline([(-0.25, 0.82), (0.92, 0.42)])
        polyline([(0.92, -0.42), (0.92, 0.42)])
        polyline([(-0.25, -0.82), (-0.25, 0.82)], dim, max(1, width))
        return

    if code == "HM":
        polyline([(-0.92, -0.62), (-0.36, -0.22), (0.10, 0.26), (0.82, 0.54)])
        polyline([(-1.05, -0.67), (0.98, -0.67)], dim, max(1, width))
        polyline([(-0.98, 0.67), (1.05, 0.67)], dim, max(1, width))
        polyline([(-0.78, -0.67), (-0.48, -0.18)], dim, max(1, width))
        polyline([(0.73, 0.67), (0.44, 0.18)], dim, max(1, width))
        for x, y in ((-1.05, -0.67), (0.98, -0.67), (-0.98, 0.67), (1.05, 0.67)):
            pixel(x, y, 0.16, hot)
        return

    if code in {"QD", "ZC", "TR", "WS", "KR", "ZD", "AG", "VD", "PA"}:
        tilt = -1 if code in {"TR", "KR"} else 1
        polyline([(-1.0, -0.92), (1.02, -0.16 * tilt), (0.22, 0.10), (0.62, 0.96), (-0.12, 0.62), (-1.0, -0.92)])
        polyline([(-0.55, -0.34), (0.36, -0.08)], dim, max(1, width))
        polyline([(0.84, 0.08), (0.84, 0.74)], dim, max(1, width))
        pixel(1.02, -0.16 * tilt, 0.12, hot)
        pixel(0.84, 0.74, 0.12, dim)
        if code in {"AG", "PA"}:
            polyline([(-0.78, 0.24), (0.28, 0.24)], ghost, max(1, width))
            pixel(-0.78, 0.24, 0.10, dim)
        return

    if code in {"OC", "CT", "OP", "GC", "CS"}:
        polyline([(-0.96, 0.72), (-0.08, -0.04)])
        for end in ((0.92, -0.86), (0.98, 0.05), (0.48, 0.96)):
            polyline([(-0.08, -0.04), end], dim, max(1, width))
            pixel(*end, 0.14, hot if code == "OC" else dim)
        pixel(-0.96, 0.72, 0.16, hot)
        if code in {"OP", "GC", "CS"}:
            polyline([(-0.86, -0.54), (-0.34, -0.04), (-0.86, 0.46)], hot, max(1, width))
            polyline([(-0.12, 0.54), (0.72, 0.54)], ghost, max(1, width))
        return

    if code in {"CL", "RC", "SA", "DV", "JL", "RA"}:
        polyline([(-0.98, 0.46), (-0.42, -0.78), (0.22, 0.72), (0.98, -0.42)])
        polyline([(-1.0, -0.46), (1.0, -0.46)], dim, max(1, width))
        polyline([(-1.0, 0.46), (1.0, 0.46)], dim, max(1, width))
        for x in (-0.68, 0.0, 0.68):
            pixel(x, 0.0, 0.13, hot if (code == "SA" and x == 0.0) else dim)
        if code in {"DV", "JL", "RA"}:
            polyline([(-0.18, -0.92), (-0.18, 0.92)], ghost, max(1, width))
            pixel(0.68, -0.58, 0.11, hot)
        return

    if code == "AD":
        polyline([(-0.92, -0.58), (-0.36, 0), (-0.92, 0.58)])
        polyline([(-0.08, 0.60), (0.88, 0.60)], dim, max(1, width))
        polyline([(-0.06, 0.02), (0.50, 0.02)], ghost, max(1, width))
        pixel(1.04, 0.60, 0.14, hot)
        return

    if code in {"GH", "TN"}:
        for index, y in enumerate((-0.62, -0.05, 0.52)):
            end_x = 0.86 - index * 0.20
            polyline([(-0.92, y), (end_x, y)], hot if index == 0 else dim, max(1, width))
            pixel(end_x + 0.16, y, 0.12, hot if code == "GH" and index == 1 else dim)
        polyline([(-0.52, -0.86), (-0.52, 0.84)], ghost, max(1, width))
        return

    polyline([(-0.56, -0.56), (0.56, -0.56), (0.56, 0.56), (-0.56, 0.56), (-0.56, -0.56)])
    polyline([(-0.92, 0), (0.92, 0)], dim, max(1, width))
    polyline([(0, -0.92), (0, 0.92)], dim, max(1, width))


def _on_black(rgb: tuple[int, int, int], alpha: int) -> tuple[int, int, int, int]:
    bounded = max(0, min(255, int(alpha)))
    return (
        int(rgb[0] * bounded / 255),
        int(rgb[1] * bounded / 255),
        int(rgb[2] * bounded / 255),
        255,
    )


def _make_letter_icon(color_rgb: tuple, text: str, size: int = 256) -> "Image.Image":
    """PIL 画 debrief 统一来源协议图标.

    保留函数名是为了兼容旧调用, 但输出已经不是品牌色字母圆。
    缓存 PNG 与入口页 Agent aperture 保持一致: 中央是 provider 细线
    sigil, 小型 code 只作为识别标签。
    """
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    pad = int(size * 0.055)
    light = (246, 248, 250)
    accent = tuple(int(channel * 0.16 + 246 * 0.84) for channel in color_rgb[:3])
    d.rectangle(
        [(pad, pad), (size - pad, size - pad)],
        fill=(1, 2, 4, 255),
        outline=_on_black(light, 68),
        width=max(1, int(size * 0.008)),
    )
    bracket = int(size * 0.105)
    for x0, y0, sx, sy in (
        (pad, pad, 1, 1),
        (size - pad, pad, -1, 1),
        (pad, size - pad, 1, -1),
        (size - pad, size - pad, -1, -1),
    ):
        d.line([(x0, y0), (x0 + sx * bracket, y0)], fill=_on_black(light, 92), width=max(1, int(size * 0.005)))
        d.line([(x0, y0), (x0, y0 + sy * bracket)], fill=_on_black(light, 92), width=max(1, int(size * 0.005)))

    # Fine dot field: Nothing/Vercel cue without using noisy gradients.
    for col in range(12):
        for row in range(10):
            if (col * 3 + row * 5 + len(text)) % 4 == 0:
                continue
            x = int(size * 0.12 + col * size * 0.066)
            y = int(size * 0.12 + row * size * 0.072)
            alpha = 22 + ((col + row) % 4) * 10
            d.rectangle(
                [(x - 1, y - 1), (x + 1, y + 1)],
                fill=_on_black((238, 242, 245), alpha),
            )

    cx = cy = size // 2
    r = int(size * 0.245)
    core = [(cx - int(r * 1.12), cy - int(r * 0.86)), (cx + int(r * 1.12), cy + int(r * 0.86))]
    d.rectangle(core, fill=_on_black(accent, 22), outline=_on_black(light, 136), width=max(1, int(size * 0.008)))
    inner = [(cx - int(r * 0.58), cy - int(r * 0.42)), (cx + int(r * 0.58), cy + int(r * 0.42))]
    d.rectangle(inner, outline=_on_black(light, 72), width=max(1, int(size * 0.005)))
    rail_y = cy - int(r * 0.66)
    d.line([(cx - int(r * 1.00), rail_y), (cx + int(r * 1.00), rail_y)], fill=_on_black(accent, 124), width=max(1, int(size * 0.005)))
    rail_y = cy + int(r * 0.66)
    d.line([(cx - int(r * 0.92), rail_y), (cx + int(r * 0.92), rail_y)], fill=_on_black(light, 96), width=max(1, int(size * 0.004)))

    code = "".join(ch for ch in text.upper() if ch.isalnum())[:2] or "AI"
    _draw_pil_sigil(d, code, cx, cy, size * 0.115)

    font = _load_bold_font(int(size * 0.072))
    bbox = d.textbbox((0, 0), code, font=font)
    label_pad_x = int(size * 0.045)
    label_pad_y = int(size * 0.024)
    label_x = size - pad - (bbox[2] - bbox[0]) - label_pad_x * 2
    label_y = pad + int(size * 0.065)
    d.rectangle(
        [
            (label_x, label_y),
            (size - pad, label_y + (bbox[3] - bbox[1]) + label_pad_y * 2),
        ],
        fill=(0, 0, 0, 255),
        outline=_on_black(light, 62),
        width=max(1, int(size * 0.004)),
    )
    d.text(
        (label_x + label_pad_x, label_y + label_pad_y - int(size * 0.002)),
        code,
        fill=_on_black(light, 218),
        font=font,
    )

    # Bottom protocol rail.
    y = size - int(size * 0.17)
    d.line(
        [(int(size * 0.20), y), (int(size * 0.80), y)],
        fill=_on_black(light, 112),
        width=max(1, int(size * 0.006)),
    )
    for x in (int(size * 0.20), int(size * 0.50), int(size * 0.80)):
        d.rectangle([(x - 3, y - 3), (x + 3, y + 3)], fill=_on_black(light, 154))
    return img


def _try_load_local(paths: list[str | None]) -> "Image.Image | None":
    from PIL import Image
    for p in paths:
        if not p:
            continue
        try:
            pp = Path(p)
            if not pp.exists():
                continue
            if pp.suffix.lower() == ".exe":
                continue
            img = Image.open(pp)
            if hasattr(img, "n_frames") and img.n_frames > 1:
                best_idx, best_area = 0, 0
                for i in range(img.n_frames):
                    img.seek(i)
                    a = img.size[0] * img.size[1]
                    if a > best_area:
                        best_area = a
                        best_idx = i
                img.seek(best_idx)
            img = img.convert("RGBA")
            if img.size != (256, 256):
                img = img.resize((256, 256), Image.LANCZOS)
            return img
        except Exception:
            continue
    return None


def _to_white_silhouette(img: "Image.Image", threshold: int = 180) -> "Image.Image":
    """二值化剪影 (锐利, 不留中间灰糊):

    - 亮度 < threshold → 不透明浅色 #f0f1f4 (主要线条/形状)
    - 亮度 >= threshold → 透明 (白底 / 高光)
    - 原本就透明的像素继续透明

    threshold 180: 适合大多数线条 logo. Hermes 中间灰能保住, 但白底/高光剥干净.
    """
    from PIL import Image as _PILImage, ImageChops
    img = img.convert("RGBA")
    grey = img.convert("L")  # 内部已把 alpha 通道乘进去
    # 硬阈值: < threshold = 255 (不透明), >= threshold = 0 (透明)
    hard_alpha = grey.point(lambda v: 255 if v < threshold else 0)
    # 再 ×原始 alpha 保证原本透明保持透明
    orig_a = img.getchannel("A")
    final_alpha = ImageChops.multiply(hard_alpha, orig_a)
    light_r = grey.point(lambda v: 240)
    light_g = grey.point(lambda v: 241)
    light_b = grey.point(lambda v: 244)
    return _PILImage.merge("RGBA", (light_r, light_g, light_b, final_alpha))


def _strip_near_white(img: "Image.Image") -> "Image.Image":
    """只剥近白底, 不动其他像素 (适合 VSCode 蓝 + 白底)."""
    img = img.convert("RGBA")
    px = img.load()
    NEAR_WHITE = 232
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            if (r + g + b) // 3 > NEAR_WHITE:
                px[x, y] = (r, g, b, 0)
    return img


def _adapt_for_dark_bg(img: "Image.Image", mode: str) -> "Image.Image":
    """按 mode 适配暗底卡片.

    mode:
      passthrough  → 不动 (logo 本身品牌色 + 透明底)
      strip_white  → 剥近白底像素 (logo 有白色背景方块)
      silhouette   → 黑白图 → 浅色剪影透明底
    """
    if mode == "silhouette":
        return _to_white_silhouette(img)
    if mode == "strip_white":
        return _strip_near_white(img)
    return img.convert("RGBA")


# 每家 logo 的适配 mode
# 全部 passthrough — 用户决定: 直接显示官方原图, 不做剪影/反相处理.
# (剪影方案在白色 logo 区上让 Hermes 隐形, 镂空感肉眼看不出, 不如直接放原图.)
_ADAPT_MODE = {profile.id: "passthrough" for profile in all_known_profiles()}


def ensure_icon(agent_id: str, force: bool = False) -> Path:
    """保证 <cache_dir>/<id>.png 存在并返回路径. force=True 重新生成."""
    profile = profile_for_agent(agent_id)
    cache = cache_dir() / f"{profile.id}.png"
    if cache.exists() and not force:
        return cache
    spec = AGENT_BRAND.get(profile.id) or _brand_spec(profile)
    # Deliberately ignore bundled/vendor logos. The app-level design language
    # uses provider-neutral source glyphs, while the text label still names the
    # source clearly for recognition and accessibility.
    img = _make_letter_icon(spec["color"], spec["display_text"])  # type: ignore[arg-type]
    img.save(cache, "PNG")
    return cache


def ensure_all_icons(force: bool = False) -> dict[str, Path]:
    """一次性生成全部 agent logo. 返回 {id: Path}."""
    out: dict[str, Path] = {}
    for aid in AGENT_BRAND:
        out[aid] = ensure_icon(aid, force=force)
    return out

"""每家 agent 的来源图标解析。

UI 现在不再把第三方品牌 logo 当作入口主视觉。Agent 在 debrief 里
统一呈现为「来源协议节点」: 黑底、冷白线框、点阵和极简 sigil。
这样用户看到的是 debrief 自己的复盘系统, 而不是一排外部产品 badge。

Cache 到平台数据目录/debrief/agent-icons/<id>.png, 第二次启动直接命中。
"""
from __future__ import annotations

import os
import platform
from pathlib import Path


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


# (id, 显示名, 品牌色 RGB, fallback 圆内文本, 优先从本地拷的真 logo 路径)
# local_paths 第 1 项是项目内 assets/agents/ 官方 logo (最高优先); 后面才走机器路径; 都没找到才走 PIL fallback.
AGENT_BRAND = {
    "claude_code": {
        "name": "Claude Code",
        "color": (217, 119, 6),
        "display_text": "Claude\nCode",
        "local_paths": [_bundled_asset("claude.png")],  # 橙色辐射星形 (Claude 经典标志)
    },
    "cursor": {
        "name": "Cursor",
        "color": (138, 92, 246),
        "display_text": "Cursor",
        "local_paths": [_bundled_asset("cursor.ico")],
    },
    "codex": {
        "name": "Codex",
        "color": (18, 18, 22),
        "display_text": "Codex",
        "local_paths": [_bundled_asset("openai.png")],
    },
    "hermes": {
        "name": "Hermes",
        "color": (215, 132, 178),
        "display_text": "Hermes",
        "local_paths": [r"C:\Users\17583\.hermes-desktop\hermes.ico"],
    },
    "vscode": {
        "name": "VSCode",
        "color": (37, 99, 235),
        "display_text": "VSCode",
        "local_paths": [
            _bundled_asset("vscode.ico"),
            r"C:\Users\17583\AppData\Local\Programs\Microsoft VS Code\resources\app\resources\win32\code_70x70.png",
        ],
    },
}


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


def _make_letter_icon(color_rgb: tuple, text: str, size: int = 256) -> "Image.Image":
    """PIL 画 debrief 统一来源协议图标.

    保留函数名是为了兼容旧调用, 但输出已经不是品牌色字母圆。
    """
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    pad = int(size * 0.055)
    d.rounded_rectangle(
        [(pad, pad), (size - pad, size - pad)],
        radius=int(size * 0.12),
        fill=(2, 3, 5, 236),
        outline=(245, 248, 250, 42),
        width=max(1, int(size * 0.008)),
    )

    # Fine dot field: Nothing/Vercel cue without using noisy gradients.
    for col in range(12):
        for row in range(10):
            if (col * 3 + row * 5 + len(text)) % 4 == 0:
                continue
            x = int(size * 0.12 + col * size * 0.066)
            y = int(size * 0.12 + row * size * 0.072)
            alpha = 22 + ((col + row) % 4) * 10
            d.ellipse(
                [(x - 1, y - 1), (x + 1, y + 1)],
                fill=(238, 242, 245, alpha),
            )

    cx = cy = size // 2
    r = int(size * 0.245)
    d.ellipse(
        [(cx - r, cy - r), (cx + r, cy + r)],
        outline=(246, 248, 250, 118),
        width=max(1, int(size * 0.01)),
    )
    d.ellipse(
        [(cx - int(r * 0.56), cy - int(r * 0.56)), (cx + int(r * 0.56), cy + int(r * 0.56))],
        outline=(246, 248, 250, 48),
        width=max(1, int(size * 0.006)),
    )

    code = "".join(ch for ch in text.upper() if ch.isalnum())[:2] or "AI"
    font = _load_bold_font(int(size * 0.13))
    bbox = d.textbbox((0, 0), code, font=font)
    d.text(
        (cx - (bbox[2] - bbox[0]) / 2, cy - (bbox[3] - bbox[1]) / 2 - int(size * 0.006)),
        code,
        fill=(246, 248, 250, 218),
        font=font,
    )

    # Bottom protocol rail.
    y = size - int(size * 0.17)
    d.line(
        [(int(size * 0.20), y), (int(size * 0.80), y)],
        fill=(246, 248, 250, 94),
        width=max(1, int(size * 0.006)),
    )
    for x in (int(size * 0.20), int(size * 0.50), int(size * 0.80)):
        d.ellipse([(x - 3, y - 3), (x + 3, y + 3)], fill=(246, 248, 250, 132))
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
_ADAPT_MODE = {
    "claude_code": "passthrough",
    "cursor":      "passthrough",
    "codex":       "passthrough",
    "hermes":      "passthrough",
    "vscode":      "passthrough",
}


def ensure_icon(agent_id: str, force: bool = False) -> Path:
    """保证 <cache_dir>/<id>.png 存在并返回路径. force=True 重新生成."""
    cache = cache_dir() / f"{agent_id}.png"
    if cache.exists() and not force:
        return cache
    spec = AGENT_BRAND.get(agent_id)
    if spec is None:
        return cache  # 不存在的 agent: 返回空路径, 上层处理
    # Deliberately ignore bundled/vendor logos. The app-level design language
    # uses provider-neutral source glyphs, while the text label still names the
    # source clearly for recognition and accessibility.
    img = _make_letter_icon(spec["color"], spec["display_text"])
    img.save(cache, "PNG")
    return cache


def ensure_all_icons(force: bool = False) -> dict[str, Path]:
    """一次性生成全部 agent logo. 返回 {id: Path}."""
    out: dict[str, Path] = {}
    for aid in AGENT_BRAND:
        out[aid] = ensure_icon(aid, force=force)
    return out

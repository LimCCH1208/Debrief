"""每家 agent 的 logo 解析。

策略:
- Hermes: 直接拷 C:\\Users\\17583\\.hermes-desktop\\hermes.ico (真官方 logo)
- 其它 4 家: PIL 画品牌色字母圆 (Claude Code 橙、Cursor 紫、VSCode 蓝、Codex 黑)

Cache 到 %APPDATA%/debrief/agent-icons/<id>.png, 第二次启动直接命中。
"""
from __future__ import annotations

import os
import platform
import shutil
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
    """PIL 画极简文字圆: 品牌色底 + 白色文字 (字号统一, 支持 \\n 多行).

    所有 5 家 fallback 都用同一个 font_size, 视觉一致.
    """
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = 4
    d.ellipse([(pad, pad), (size - pad, size - pad)], fill=color_rgb + (255,))

    # ★ 统一字号: 多行/单行都用同一个 size (不因字数自适应)
    UNIFIED_FONT_SIZE = int(size * 0.22)
    font = _load_bold_font(UNIFIED_FONT_SIZE)

    lines = text.split("\n")
    # 每行高度: textbbox 取每行单独的高, 取最大
    line_h = 0
    line_widths: list[tuple[int, int, int, int]] = []
    for line in lines:
        bbox = d.textbbox((0, 0), line, font=font)
        line_widths.append(bbox)
        line_h = max(line_h, bbox[3] - bbox[1])
    line_gap = int(line_h * 0.18)
    total_h = line_h * len(lines) + line_gap * (len(lines) - 1)
    y0 = (size - total_h) // 2 - int(size * 0.02)
    for i, line in enumerate(lines):
        bbox = line_widths[i]
        tw = bbox[2] - bbox[0]
        x = (size - tw) // 2 - bbox[0]
        y = y0 + i * (line_h + line_gap) - bbox[1]
        d.text((x, y), line, fill=(245, 246, 248, 255), font=font)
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
    img = _try_load_local(spec.get("local_paths", []))
    if img is None:
        img = _make_letter_icon(spec["color"], spec["display_text"])
    else:
        img = _adapt_for_dark_bg(img, mode=_ADAPT_MODE.get(agent_id, "passthrough"))
    img.save(cache, "PNG")
    return cache


def ensure_all_icons(force: bool = False) -> dict[str, Path]:
    """一次性生成全部 agent logo. 返回 {id: Path}."""
    out: dict[str, Path] = {}
    for aid in AGENT_BRAND:
        out[aid] = ensure_icon(aid, force=force)
    return out

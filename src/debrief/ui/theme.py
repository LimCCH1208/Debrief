"""配色 / 字体 / QSS 片段 / spacing tokens.

Award UI pass: 从"纯黑科技感"转向 calibrated near-future palette:
- 窗口底色保留黑场, 但 IDE 和工作面使用 Cursor/Codex 式深石墨色.
- 色彩只用于当前路径 / 关键行动 / 风险提示, 避免满屏彩色 CTA.
- 列表、输入框、按钮默认去卡片化, 给局部自绘界面留出空间感.
- 字体优先系统 UI face, 代码区用系统等宽字体.
"""
from __future__ import annotations

import os
import platform


# ---------- 颜色 token ----------
BG_DEEPEST  = "#030403"   # graphite black-field window base; avoids dead pure black
BG          = BG_DEEPEST  # 兼容旧引用
BG_PANEL    = "#090A09"   # Codex/Cursor sidebar graphite
BG_SURFACE  = "#10110F"   # quiet working surface, not pure black
BG_ELEVATED = "#171914"   # active source surface / popover
BG_EDITOR   = "#171B1D"   # Cursor/Codex code canvas cool graphite
BG_EDITOR_GUTTER = "#101416"
BG_HOVER    = "#1E211B"   # hover 态
BG_SELECTED = "#242A24"   # selected, cool signal, not bright blue
BG_OVERLAY  = "#0E100E"   # popup / menu

# Internal learning scenes sit one step above the homepage black field. This
# keeps long reading sessions calm without changing the approved Agent entry.
WORKSPACE_BG = "#0B0D0C"
WORKSPACE_PANEL = "#101310"
WORKSPACE_SURFACE = "#151816"
WORKSPACE_ELEVATED = "#1B1F1C"
WORKSPACE_HAIRLINE = "rgba(255,255,255,20)"

FG          = "#F3F1EA"   # Apple-like warm white, avoids blue chalkiness
FG_DIM      = "#A8AAA3"   # 次要文字 / 提示
FG_FAINT    = "#787D75"   # 极弱但仍可读

ACCENT      = "#A6AAA3"   # quiet silver-green focus; blue is reserved for source identities
ACCENT_ACTION = "#40443F" # dark neutral action fill with readable white contrast
ACCENT_ACTION_HOVER = "#4B504A"
ACCENT_ACTION_PRESSED = "#343833"
ACCENT_DIM  = "rgba(166,170,163,54)"
ACCENT_SOFT = "rgba(166,170,163,22)"
ACCENT_MINT = "#89B4A5"
ACCENT_AMBER = "#B7AA84"
ACCENT_LILAC = "#AAA4BC"
ACCENT_CYAN = "#8FAFC0"
ACCENT_CORAL = "#B89B92"
ACCENT_PLUM = "#A99FBA"

# Debt map tones: narrow hue range for dark UI, with risk shown by warmth,
# not rainbow category colors.
DEBT_PRIMARY = "#9FB8C7"
DEBT_SECONDARY = "#8295A0"
DEBT_MUTED = "#A5AAA7"
DEBT_RISK = "#B6A889"
DEBT_TRACE = "rgba(159,184,199,42)"

BORDER      = "rgba(255,255,255,18)"
BORDER_SOFT = "rgba(255,255,255,10)"
BORDER_HOT  = "rgba(166,170,163,118)"
FOCUS_RING  = "rgba(166,170,163,145)"

# Scene-light tokens used by handcrafted surfaces. These keep the app from
# drifting into one-off black/white washes while staying low-power enough for
# long code-reading sessions.
SCENE_LIGHT = "rgba(246,248,250,18)"
SCENE_LIGHT_SOFT = "rgba(246,248,250,8)"
SCENE_SIGNAL = "rgba(226,228,220,44)"
SCENE_SIGNAL_SOFT = "rgba(226,228,220,16)"
SCENE_FLOOR = "rgba(0,0,0,132)"
SCENE_HAIRLINE = "rgba(255,255,255,14)"

EDITOR_BG_QSS = "rgba(23,27,29,246)"
EDITOR_GUTTER_QSS = "rgba(16,20,22,255)"
FIELD_BG_QSS = "rgba(14,16,14,218)"
FIELD_BG_FAINT_QSS = "rgba(14,16,14,172)"
FIELD_BG_MUTED_QSS = "rgba(14,16,14,150)"
PANEL_BG_QSS = "rgba(8,9,8,238)"

# 概念状态色
STATUS_PENDING  = FG_FAINT
STATUS_LEARNING = ACCENT_AMBER
STATUS_MASTERED = ACCENT_MINT

# ---------- 字体 ----------
# Inter / JetBrains Mono 优先, assets/fonts/ 没 bundle 时退到系统字体
_PLATFORM = platform.system().lower()
if _PLATFORM == "darwin":
    FONT_UI = '".AppleSystemUIFont", "Helvetica Neue", "PingFang SC", "Noto Sans CJK SC", "Hiragino Sans GB", "Segoe UI", "Microsoft YaHei UI"'
    FONT_MONO = '"Menlo", "Monaco"'
elif _PLATFORM == "windows":
    FONT_UI = '"Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC", "Segoe UI"'
    FONT_MONO = '"JetBrains Mono", "Cascadia Code", "Consolas", "Courier New"'
else:
    FONT_UI = '"Noto Sans CJK SC", "Noto Sans SC", "DejaVu Sans", "Liberation Sans", sans-serif'
    FONT_MONO = '"JetBrains Mono", "Noto Sans Mono CJK SC", "DejaVu Sans Mono", monospace'

FONT_UI_FAMILIES = tuple(name.strip().strip('"') for name in FONT_UI.split(","))
FONT_MONO_FAMILIES = tuple(name.strip().strip('"') for name in FONT_MONO.split(","))


# ---------- spacing token ----------
SPACE_XS  = 4
SPACE_SM  = 8
SPACE_MD  = 12
SPACE_LG  = 16
SPACE_XL  = 24
SPACE_2XL = 32
SPACE_3XL = 40


# ---------- 全局 QSS ----------
GLOBAL_QSS = f"""
QWidget {{
    background: {BG};
    color: {FG};
    font-size: 13px;
}}
QMainWindow {{ background: {BG}; }}
QWidget#AppShellRoot {{ background: {BG}; }}

QSplitter::handle {{
    background: rgba(255,255,255,7);
}}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical   {{ height: 1px; }}

QScrollBar:vertical {{
    background: transparent; width: 8px; margin: 0;
}}
QScrollBar::handle:vertical {{
    background: rgba(226,228,220,28); min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(245,248,250,48);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}

QScrollBar:horizontal {{
    background: transparent; height: 8px; margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: rgba(226,228,220,28); min-width: 24px;
}}
QScrollBar::handle:horizontal:hover {{
    background: rgba(245,248,250,48);
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ height: 0; }}

QTreeView, QListView, QListWidget {{
    background: transparent;
    border: none;
    outline: 0;
    show-decoration-selected: 1;
}}
QTreeView::item, QListWidget::item {{
    padding: 4px 6px;
    border: none;
}}
QTreeView::item:hover, QListWidget::item:hover {{
    background: rgba(255,255,255,5);
}}
QTreeView::item:selected, QListWidget::item:selected {{
    background: rgba(226,228,220,10);
    color: {FG};
}}

QPlainTextEdit, QTextEdit, QLineEdit {{
    background: rgba(15,16,14,194);
    color: {FG};
    border: 1px solid rgba(255,255,255,0);
    border-top-color: rgba(255,255,255,18);
    border-bottom-color: rgba(255,255,255,7);
    font-family: {FONT_MONO};
    selection-background-color: {ACCENT_DIM};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 1px solid rgba(166,170,163,62);
    border-top-color: {BORDER_HOT};
    border-bottom-color: rgba(166,170,163,30);
}}

QPushButton {{
    background: rgba(255,255,255,3);
    color: {FG};
    border: 1px solid rgba(255,255,255,0);
    border-top-color: rgba(255,255,255,18);
    border-bottom-color: rgba(255,255,255,7);
    padding: 7px 14px;
    font-family: {FONT_UI};
}}
QPushButton:hover {{
    background: rgba(226,228,220,7);
    border-top-color: rgba(255,255,255,28);
    border-bottom-color: rgba(166,170,163,28);
}}
QPushButton:focus {{
    border: 1px solid rgba(166,170,163,58);
    border-top-color: {FOCUS_RING};
}}
QPushButton:pressed {{
    background: rgba(226,228,220,11);
}}

QLabel {{ background: transparent; }}

QDialog {{ background: {BG}; }}
"""


# ---------- 主/次操作按钮 QSS (Workflow B+ 视觉引导补救) ----------
# 主操作按钮: black-field command node + restrained accent edge.
PRIMARY_BTN_QSS = f"""
QPushButton {{
    background: rgba(166,170,163,22);
    color: {FG};
    border: 1px solid rgba(166,170,163,46);
    border-top-color: rgba(255,255,255,26);
    border-bottom-color: rgba(166,170,163,62);
    padding: 7px 16px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: rgba(166,170,163,34);
    border-top-color: rgba(255,255,255,34);
    border-bottom-color: rgba(166,170,163,86);
}}
QPushButton:pressed {{
    background: rgba(166,170,163,18);
}}
QPushButton:focus {{
    border: 1px solid {FOCUS_RING};
}}
QPushButton:disabled {{
    background: rgba(255,255,255,4);
    color: {FG_DIM};
    border: 1px solid rgba(255,255,255,10);
}}
"""

# 次操作按钮: transparent command, only appears on intent.
SECONDARY_BTN_QSS = f"""
QPushButton {{
    background: transparent;
    color: {FG};
    border: 1px solid rgba(255,255,255,0);
    border-top-color: rgba(255,255,255,16);
    border-bottom-color: rgba(255,255,255,6);
    padding: 7px 14px;
}}
QPushButton:hover {{
    background: rgba(255,255,255,6);
    border-top-color: rgba(255,255,255,26);
    border-bottom-color: rgba(166,170,163,36);
    color: {FG};
}}
QPushButton:focus {{
    border: 1px solid rgba(166,170,163,58);
    border-top-color: {FOCUS_RING};
}}
QPushButton:pressed {{
    background: rgba(255,255,255,10);
}}
QPushButton:disabled {{
    color: {FG_FAINT};
    border: 1px solid rgba(255,255,255,8);
}}
"""


# ---------- 反馈色 (lesson grade / 状态行) ----------
GRADE_CORRECT = STATUS_MASTERED
GRADE_PARTIAL = STATUS_LEARNING
GRADE_WRONG   = "#FF8A8A"


def reduce_motion_enabled() -> bool:
    """Return True when UI motion should be reduced for screenshots/accessibility."""
    for key in ("DEBRIEF_REDUCE_MOTION", "QT_ACCESSIBILITY_REDUCE_MOTION"):
        value = os.environ.get(key)
        if value is None:
            continue
        if value.strip().lower() in {"1", "true", "yes", "on"}:
            return True
    return False

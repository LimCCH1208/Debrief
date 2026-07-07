"""配色 / 字体 / QSS 片段 / spacing & radius tokens.

Award UI pass: 从"专业 IDE 炭黑"转向 black-field product system:
- 窗口底色接近纯黑, 默认控件退成低反光平面和发丝线.
- 色彩只用于当前路径 / 关键行动 / 风险提示, 避免满屏彩色 CTA.
- 列表、输入框、按钮默认去卡片化, 给局部自绘界面留出空间感.
- 字体优先系统 UI face, 代码区用系统等宽字体.
"""
from __future__ import annotations

import os
import platform


# ---------- 颜色 token ----------
BG_DEEPEST  = "#000000"   # black-field window base
BG          = BG_DEEPEST  # 兼容旧引用
BG_PANEL    = "#030406"   # sidebar / large surface
BG_SURFACE  = "#06080B"   # quiet control surface
BG_ELEVATED = "#0A0D11"   # active card / popover
BG_EDITOR   = "#020304"   # code canvas
BG_HOVER    = "#0D1116"   # hover 态
BG_SELECTED = "#10161C"   # selected, cool signal, not bright blue
BG_OVERLAY  = "#030507"   # popup / menu

FG          = "#F2F2F7"   # 主前景
FG_DIM      = "#A2A7B0"   # 次要文字 / 提示
FG_FAINT    = "#747B86"   # 极弱但仍可读

ACCENT      = "#7EAED3"   # focus/link blue, intentionally desaturated
ACCENT_ACTION = "#176CA8" # primary action fill, darker than system blue
ACCENT_ACTION_HOVER = "#1F7DBF"
ACCENT_ACTION_PRESSED = "#115784"
ACCENT_DIM  = "rgba(126,174,211,54)"
ACCENT_SOFT = "rgba(126,174,211,22)"
ACCENT_MINT = "#86B5A7"
ACCENT_AMBER = "#B8AA84"
ACCENT_LILAC = "#A9A3BC"
ACCENT_CYAN = "#8FAFC0"
ACCENT_CORAL = "#B89B92"
ACCENT_PLUM = "#AAA1BC"

# Debt map tones: narrow hue range for dark UI, with risk shown by warmth,
# not rainbow category colors.
DEBT_PRIMARY = "#9FB8C7"
DEBT_SECONDARY = "#7F93A0"
DEBT_MUTED = "#A4AAB2"
DEBT_RISK = "#B6A889"
DEBT_TRACE = "rgba(159,184,199,42)"

BORDER      = "rgba(255,255,255,18)"
BORDER_SOFT = "rgba(255,255,255,10)"
BORDER_HOT  = "rgba(126,174,211,118)"
FOCUS_RING  = "rgba(126,174,211,145)"

# 概念状态色
STATUS_PENDING  = FG_FAINT
STATUS_LEARNING = ACCENT_AMBER
STATUS_MASTERED = ACCENT_MINT

# ---------- 字体 ----------
# Inter / JetBrains Mono 优先, assets/fonts/ 没 bundle 时退到系统字体
if platform.system().lower() == "darwin":
    FONT_UI = '"SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Inter", "Segoe UI", "Microsoft YaHei UI"'
    FONT_MONO = '"SF Mono", "Menlo", "Monaco"'
else:
    FONT_UI = '"Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"'
    FONT_MONO = '"JetBrains Mono", "Cascadia Code", "Consolas", "SF Mono"'


# ---------- spacing / radius token ----------
SPACE_XS  = 4
SPACE_SM  = 8
SPACE_MD  = 12
SPACE_LG  = 16
SPACE_XL  = 24
SPACE_2XL = 32
SPACE_3XL = 40

RADIUS_SM = 3
RADIUS_MD = 5
RADIUS_LG = 8


# ---------- 全局 QSS ----------
GLOBAL_QSS = f"""
QWidget {{
    background: {BG};
    color: {FG};
    font-size: 13px;
}}
QMainWindow {{ background: {BG}; }}

QSplitter::handle {{
    background: rgba(255,255,255,8);
}}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical   {{ height: 1px; }}

QScrollBar:vertical {{
    background: transparent; width: 8px; margin: 0;
}}
QScrollBar::handle:vertical {{
    background: rgba(255,255,255,34); border-radius: 4px; min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(255,255,255,52);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}

QScrollBar:horizontal {{
    background: transparent; height: 8px; margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: rgba(255,255,255,34); border-radius: 4px; min-width: 24px;
}}
QScrollBar::handle:horizontal:hover {{
    background: rgba(255,255,255,52);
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
    background: rgba(255,255,255,6);
}}
QTreeView::item:selected, QListWidget::item:selected {{
    background: rgba(255,255,255,10);
    color: {FG};
}}

QPlainTextEdit, QTextEdit, QLineEdit {{
    background: rgba(1,2,4,188);
    color: {FG};
    border: 1px solid rgba(255,255,255,0);
    border-top-color: rgba(255,255,255,18);
    border-bottom-color: rgba(255,255,255,7);
    border-radius: {RADIUS_MD}px;
    font-family: {FONT_MONO};
    selection-background-color: {ACCENT_DIM};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 1px solid rgba(126,174,211,62);
    border-top-color: {BORDER_HOT};
    border-bottom-color: rgba(126,174,211,30);
}}

QPushButton {{
    background: rgba(255,255,255,4);
    color: {FG};
    border: 1px solid rgba(255,255,255,0);
    border-top-color: rgba(255,255,255,18);
    border-bottom-color: rgba(255,255,255,7);
    border-radius: {RADIUS_LG}px;
    padding: 7px 14px;
    font-family: {FONT_UI};
}}
QPushButton:hover {{
    background: rgba(255,255,255,8);
    border-top-color: rgba(255,255,255,28);
    border-bottom-color: rgba(126,174,211,28);
}}
QPushButton:focus {{
    border: 1px solid rgba(126,174,211,58);
    border-top-color: {FOCUS_RING};
}}
QPushButton:pressed {{
    background: rgba(255,255,255,12);
}}

QLabel {{ background: transparent; }}

QMenuBar {{
    background: #000000;
    color: {FG_DIM};
    font-family: {FONT_UI};
    font-size: 12px;
    border-bottom: 1px solid rgba(255,255,255,10);
}}
QMenuBar::item {{
    background: transparent;
    padding: 5px 12px;
    color: {FG_DIM};
}}
QMenuBar::item:selected {{
    background: rgba(255,255,255,8);
    color: {FG};
}}
QMenuBar::item:pressed {{
    background: rgba(255,255,255,12);
    color: {FG};
}}

QMenu {{
    background: rgba(1,2,4,244);
    border: 1px solid rgba(255,255,255,18);
    color: {FG};
    font-family: {FONT_UI};
    font-size: 12px;
    padding: 5px;
}}
QMenu::item {{ padding: 7px 20px; border-radius: {RADIUS_SM}px; color: {FG_DIM}; }}
QMenu::item:selected {{
    background: rgba(255,255,255,10);
    color: {FG};
}}

QDialog {{ background: {BG}; }}
"""


# ---------- 主/次操作按钮 QSS (Workflow B+ 视觉引导补救) ----------
# 主操作按钮: black-field command node + restrained accent edge.
PRIMARY_BTN_QSS = f"""
QPushButton {{
    background: rgba(126,174,211,22);
    color: {FG};
    border: 1px solid rgba(126,174,211,46);
    border-top-color: rgba(255,255,255,26);
    border-bottom-color: rgba(126,174,211,62);
    border-radius: {RADIUS_LG}px;
    padding: 7px 16px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: rgba(126,174,211,34);
    border-top-color: rgba(255,255,255,34);
    border-bottom-color: rgba(126,174,211,86);
}}
QPushButton:pressed {{
    background: rgba(126,174,211,18);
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

# 次操作按钮: transparent command, only materializes on intent.
SECONDARY_BTN_QSS = f"""
QPushButton {{
    background: transparent;
    color: {FG};
    border: 1px solid rgba(255,255,255,0);
    border-top-color: rgba(255,255,255,16);
    border-bottom-color: rgba(255,255,255,6);
    border-radius: {RADIUS_LG}px;
    padding: 7px 14px;
}}
QPushButton:hover {{
    background: rgba(255,255,255,6);
    border-top-color: rgba(255,255,255,26);
    border-bottom-color: rgba(126,174,211,36);
    color: {FG};
}}
QPushButton:focus {{
    border: 1px solid rgba(126,174,211,58);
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

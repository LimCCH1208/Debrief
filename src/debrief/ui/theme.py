"""配色 / 字体 / QSS 片段 / spacing & radius tokens.

Workflow B 2026-06-11: 切到更深 / 更冷 / 更"专业 IDE"配色:
- 比 VSCode Dark+ 更深一档 (BG_DEEPEST #0e0e0e / BG_PANEL #141414 / BG_EDITOR #181818)
- accent 蓝偏冷, status 色稍降饱和
- 新增 SPACE_*/RADIUS_* token, 给 layout 用统一节奏
- 字体优先 Inter / JetBrains Mono (assets/fonts 没 bundle 时 fallback 系统)
"""
from __future__ import annotations

import platform


# ---------- 颜色 token (Workflow B 重写) ----------
BG_DEEPEST  = "#0e0e0e"   # 最深底, 用于全局背景 / window
BG          = BG_DEEPEST  # 兼容旧引用
BG_PANEL    = "#141414"   # sidebar / panel
BG_EDITOR   = "#181818"   # 代码区 / editor
BG_HOVER    = "#1a1a1a"   # hover 态
BG_SELECTED = "#292929"   # 选中态
BG_OVERLAY  = "#141414"   # popup / menu 底, 与 panel 同档

FG          = "#d6d6dd"   # 主前景
FG_DIM      = "#6d6d6d"   # 次要文字 / 提示
FG_FAINT    = "#4a4a4a"   # 极弱 (注释/占位)

ACCENT      = "#228df2"   # 主蓝
ACCENT_DIM  = "rgba(34,141,242,90)"  # 半透明蓝 (selection / hover overlay)

BORDER      = "#2a2a2a"   # 通用边
BORDER_HOT  = "#228df2"   # focus 边 = ACCENT

# 概念状态色 (Workflow B 降饱和)
STATUS_PENDING  = "#6d6d6d"
STATUS_LEARNING = "#c98c4a"
STATUS_MASTERED = "#5fb88f"

# ---------- 字体 ----------
# Inter / JetBrains Mono 优先, assets/fonts/ 没 bundle 时退到系统字体
if platform.system().lower() == "darwin":
    FONT_UI = '"PingFang SC", "Hiragino Sans GB", "Inter", "Segoe UI", "Microsoft YaHei UI"'
    FONT_MONO = '"Menlo", "Monaco"'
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

RADIUS_SM = 3
RADIUS_MD = 4
RADIUS_LG = 6


# ---------- 全局 QSS ----------
GLOBAL_QSS = f"""
QWidget {{
    background: {BG};
    color: {FG};
    font-size: 13px;
}}
QMainWindow {{ background: {BG}; }}

QSplitter::handle {{
    background: {BORDER};
}}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical   {{ height: 1px; }}

QScrollBar:vertical {{
    background: transparent; width: 8px; margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {FG_FAINT}; border-radius: 4px; min-height: 24px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}

QScrollBar:horizontal {{
    background: transparent; height: 8px; margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: {FG_FAINT}; border-radius: 4px; min-width: 24px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ height: 0; }}

QTreeView, QListView, QListWidget {{
    background: {BG_PANEL};
    border: none;
    outline: 0;
    show-decoration-selected: 1;
}}
QTreeView::item, QListWidget::item {{
    padding: 4px 6px;
    border: none;
}}
QTreeView::item:hover, QListWidget::item:hover {{
    background: {BG_HOVER};
}}
QTreeView::item:selected, QListWidget::item:selected {{
    background: {BG_SELECTED};
    color: {FG};
}}

QPlainTextEdit, QTextEdit, QLineEdit {{
    background: {BG_EDITOR};
    color: {FG};
    border: 1px solid {BORDER};
    border-radius: 4px;
    font-family: {FONT_MONO};
    selection-background-color: {ACCENT_DIM};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 1px solid {BORDER_HOT};
}}

QPushButton {{
    background: {BG_PANEL};
    color: {FG};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 6px 14px;
    font-family: {FONT_UI};
}}
QPushButton:hover {{
    background: {BG_HOVER};
    border-color: {BORDER_HOT};
}}
QPushButton:pressed {{
    background: {BG_SELECTED};
}}

QLabel {{ background: transparent; }}

QMenuBar {{
    background: {BG_PANEL};
    color: {FG};
    font-family: {FONT_UI};
    font-size: 13px;
    border-bottom: 1px solid {BORDER};
}}
QMenuBar::item {{
    background: transparent;
    padding: 6px 12px;
    color: {FG};
}}
QMenuBar::item:selected {{ background: {BG_HOVER}; }}
QMenuBar::item:pressed {{ background: {BG_SELECTED}; }}

QMenu {{
    background: {BG_OVERLAY};
    border: 1px solid {BORDER};
    color: {FG};
    font-family: {FONT_UI};
    font-size: 13px;
    padding: 4px;
}}
QMenu::item {{ padding: 6px 18px; border-radius: 3px; color: {FG}; }}
QMenu::item:selected {{ background: {BG_SELECTED}; }}

QDialog {{ background: {BG}; }}
"""


# ---------- 主/次操作按钮 QSS (Workflow B+ 视觉引导补救) ----------
# 主操作按钮: accent 填充 + 白字 (运行/提交/提问/下一课/重新生成/解锁)
PRIMARY_BTN_QSS = f"""
QPushButton {{
    background: {ACCENT};
    color: white;
    border: 1px solid {BORDER_HOT};
    border-radius: {RADIUS_MD}px;
    padding: 6px 14px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: #4a9cf5;
}}
QPushButton:pressed {{
    background: #1a73d4;
}}
QPushButton:disabled {{
    background: {BG_HOVER};
    color: {FG_DIM};
    border: 1px solid {BORDER};
}}
"""

# 次操作按钮: 透明背景 + border, hover 变 accent (取消/跳过/看提示/关闭/3 个说明)
SECONDARY_BTN_QSS = f"""
QPushButton {{
    background: transparent;
    color: {FG};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_MD}px;
    padding: 6px 14px;
}}
QPushButton:hover {{
    border: 1px solid {ACCENT};
    color: {ACCENT};
}}
QPushButton:pressed {{
    background: {BG_HOVER};
}}
QPushButton:disabled {{
    color: {FG_FAINT};
    border: 1px solid {BORDER};
}}
"""


# ---------- 反馈色 (lesson grade / 状态行) ----------
GRADE_CORRECT = STATUS_MASTERED   # 软绿 #5fb88f
GRADE_PARTIAL = STATUS_LEARNING   # 暖橙 #c98c4a
GRADE_WRONG   = "#d96b6b"         # 软红 (比纯 #f48771 略稳)

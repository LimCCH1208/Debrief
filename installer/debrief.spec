# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec —— debrief 打包配置。

- onedir 模式 (一个文件夹, 启动快, 排查方便)
- windowed=True (不弹 console)
- macOS 下额外生成 debrief.app
- collect_all() litellm / PySide6 / loguru / pygments (动态 import 大户)
- 排除 WebEngine / Qt3D / Multimedia 等不用的 Qt 模块, 砍体积

跑法:
    # Windows
    .venv\\Scripts\\python.exe -m PyInstaller installer\\debrief.spec --noconfirm

    # macOS
    .venv/bin/python -m PyInstaller installer/debrief.spec --noconfirm
"""
from __future__ import annotations

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

HERE = Path(SPECPATH).resolve()
PROJECT_ROOT = HERE.parent

# ---------- 动态 import 大户 ----------
litellm_datas, litellm_binaries, litellm_hiddenimports = collect_all("litellm")
pyside_datas, pyside_binaries, pyside_hiddenimports = collect_all("PySide6")
loguru_datas, loguru_binaries, loguru_hiddenimports = collect_all("loguru")
pygments_datas, pygments_binaries, pygments_hiddenimports = collect_all("pygments")

# ---------- 过滤 PySide6 没用到的模块 ----------
_QT_UNUSED_PATTERNS = [
    "WebEngine", "WebChannel", "WebSocket", "WebView",
    "Quick", "Qml",
    "Qt3D", "3DCore", "3DRender", "3DInput", "3DLogic", "3DAnimation", "3DExtras",
    "Charts", "DataVisualization",
    "Multimedia", "avcodec", "avformat", "avutil", "swresample", "swscale",
    "Positioning", "Location", "Sensors",
    "SerialPort", "SerialBus", "Bluetooth", "Nfc",
    "RemoteObjects", "Scxml", "StateMachine",
    "TextToSpeech", "SpatialAudio",
    "Pdf",
    "Designer", "UiTools", "Help",
    "Assistant", "Linguist",
    "OpenGL", "opengl32sw",
    "Sql", "qsqlibase", "qsqlmimer", "qsqloci", "qsqlpsql", "qsqlmysql", "qsqlodbc",
    "HttpServer",
    "Graphs",
    "Test",
]


def _is_unused_qt(dest_path: str) -> bool:
    p = dest_path.replace("\\", "/").lower()
    return any(pat.lower() in p for pat in _QT_UNUSED_PATTERNS)


def _filter_qt(items):
    return [e for e in items if not _is_unused_qt(e[0] if e else "")]


pyside_datas = _filter_qt(pyside_datas)
pyside_binaries = _filter_qt(pyside_binaries)

# ---------- 显式 hiddenimports ----------
hidden = [
    # tiktoken 编码注册表是 setuptools entry-point 动态加载的
    "tiktoken_ext",
    "tiktoken_ext.openai_public",
    # debrief 自身的所有子模块
    *collect_submodules("debrief"),
]
hidden += litellm_hiddenimports + pyside_hiddenimports + loguru_hiddenimports + pygments_hiddenimports

# ---------- datas ----------
datas = []

# schema.sql 必须打进去 —— DB.__init__ 要读它
schema_file = PROJECT_ROOT / "src" / "debrief" / "data" / "schema.sql"
if schema_file.exists():
    datas.append((str(schema_file), "debrief/data"))

# v0.3d: assets/agents/ 官方 logo 打入 _MEIPASS
agents_dir = PROJECT_ROOT / "assets" / "agents"
if agents_dir.exists():
    for f in agents_dir.iterdir():
        # 只打官方 logo (跳过 .preview.png 调试文件)
        if f.is_file() and f.suffix.lower() in (".ico", ".png") and ".preview" not in f.name:
            datas.append((str(f), "assets/agents"))

# Workflow B: assets/icons/ (Lucide SVG) + assets/fonts/ (Inter/JetBrains TTF) 打入
icons_dir = PROJECT_ROOT / "assets" / "icons"
if icons_dir.exists():
    datas.append((str(icons_dir), "assets/icons"))
fonts_dir = PROJECT_ROOT / "assets" / "fonts"
if fonts_dir.exists():
    datas.append((str(fonts_dir), "assets/fonts"))

config_example = PROJECT_ROOT / "config.example.json"
if config_example.exists():
    datas.append((str(config_example), "."))

env_example = PROJECT_ROOT / ".env.example"
if env_example.exists():
    datas.append((str(env_example), "."))

datas += litellm_datas + pyside_datas + loguru_datas + pygments_datas
binaries = litellm_binaries + pyside_binaries + loguru_binaries + pygments_binaries

# ---------- 入口 ----------
entry_script = str(PROJECT_ROOT / "installer" / "launcher.py")

a = Analysis(
    [entry_script],
    pathex=[str(PROJECT_ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "scipy",
        "numpy.distutils",
        "tkinter",
        "sagemaker",
        "botocore",
        "boto3",
        # debrief 用不到的 pyautogui/pynput/mss 全 drop
        "pyautogui",
        "pynput",
        "mss",
        "pywinauto",
        # PIL 不能 exclude — v0.3 agent_icons 用它画 fallback 字母圆
        # Qt 大模块 drop
        "PySide6.QtWebEngine",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtWebChannel",
        "PySide6.QtWebSockets",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.QtQuickWidgets",
        "PySide6.QtQml",
        "PySide6.QtQmlModels",
        "PySide6.QtQmlWorkerScript",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.Qt3DAnimation",
        "PySide6.Qt3DExtras",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtPositioning",
        "PySide6.QtLocation",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtSerialBus",
        "PySide6.QtBluetooth",
        "PySide6.QtNfc",
        "PySide6.QtRemoteObjects",
        "PySide6.QtScxml",
        "PySide6.QtStateMachine",
        "PySide6.QtTextToSpeech",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtDesigner",
        "PySide6.QtUiTools",
        "PySide6.QtTest",
        "PySide6.QtHelp",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtSql",
        "PySide6.QtSpatialAudio",
        "PySide6.QtHttpServer",
        "PySide6.QtGraphs",
        "PySide6.QtGraphsWidgets",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="debrief",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="debrief",
)

if sys.platform == "darwin":
    app_icon = PROJECT_ROOT / "assets" / "app_icon.png"
    app = BUNDLE(
        coll,
        name="debrief.app",
        icon=str(app_icon),
        bundle_identifier="ai.debrief.app",
        info_plist={
            "CFBundleName": "debrief",
            "CFBundleDisplayName": "debrief",
            "CFBundleShortVersionString": "0.1.0",
            "NSHighResolutionCapable": True,
        },
    )

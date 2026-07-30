# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec —— debrief 打包配置。

- onedir 模式 (一个文件夹, 启动快, 排查方便)
- windowed=True (不弹 console)
- macOS 下额外生成 debrief.app
- LiteLLM 动态子模块进 PYZ，只额外携带运行时读取的离线模型表
- PySide6 交给标准 hook 按实际 import 收集, 避免把 Qt3D / Quick / WebView 全塞进 bundle

跑法:
    # Windows
    .venv\\Scripts\\python.exe -m PyInstaller installer\\debrief.spec --noconfirm

    # macOS
    .venv/bin/python -m PyInstaller installer/debrief.spec --noconfirm

    # Linux
    .venv/bin/python -m PyInstaller installer/debrief.spec --noconfirm
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, get_package_paths

HERE = Path(SPECPATH).resolve()
PROJECT_ROOT = HERE.parent
PROJECT_METADATA = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
APP_VERSION = str(PROJECT_METADATA["version"])
PUBLIC_SOURCE_MANIFEST = PROJECT_ROOT / "PUBLIC_SOURCE_MANIFEST.json"


def _git_commit() -> str:
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    })
    result = subprocess.run(
        [
            "git",
            "-c",
            "core.fsmonitor=false",
            "-c",
            f"core.hooksPath={os.devnull}",
            "rev-parse",
            "HEAD",
        ],
        cwd=PROJECT_ROOT,
        env=env,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    commit = result.stdout.strip()
    return commit if re.fullmatch(r"[0-9a-f]{40,64}", commit) else "unknown"


public_manifest = (
    json.loads(PUBLIC_SOURCE_MANIFEST.read_text(encoding="utf-8"))
    if PUBLIC_SOURCE_MANIFEST.is_file()
    else {}
)
BUILD_NUMBER = (
    os.environ.get("DEBRIEF_BUILD_NUMBER", "").strip()
    or str(public_manifest.get("public_build_floor") or "1")
)
SOURCE_COMMIT = (
    os.environ.get("DEBRIEF_SOURCE_COMMIT", "").strip()
    or str(public_manifest.get("source_commit") or "").strip()
    or _git_commit()
)
REPOSITORY_COMMIT = _git_commit()
DELIVERY_KIND = (
    os.environ.get("DEBRIEF_DELIVERY_KIND", "").strip()
    or ("public-source-qa" if public_manifest else "local-build")
)
if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", BUILD_NUMBER):
    raise ValueError("DEBRIEF_BUILD_NUMBER must contain digits and dots")
if not re.fullmatch(r"[0-9a-f]{40,64}", SOURCE_COMMIT):
    raise ValueError("DEBRIEF_SOURCE_COMMIT must be a full Git object id")
TARGET_ARCH = os.environ.get("DEBRIEF_TARGET_ARCH", "").strip() or None
CODESIGN_IDENTITY = os.environ.get("DEBRIEF_CODESIGN_IDENTITY", "").strip() or None
LOCAL_QA_SIGNING = os.environ.get("DEBRIEF_LOCAL_QA_SIGNING", "").strip() == "1"
ENTITLEMENTS_FILE = PROJECT_ROOT / "installer" / (
    "debrief-local-qa.entitlements"
    if LOCAL_QA_SIGNING
    else "debrief.entitlements"
)

# ---------- 动态 import 大户 ----------
_, litellm_package_dir = get_package_paths("litellm")
litellm_package_path = Path(litellm_package_dir)
litellm_datas = [
    (str(litellm_package_path / "model_prices_and_context_window_backup.json"), "litellm"),
    (str(litellm_package_path / "anthropic_beta_headers_config.json"), "litellm"),
    (str(litellm_package_path / "containers" / "endpoints.json"), "litellm/containers"),
    (
        str(
            litellm_package_path
            / "integrations"
            / "generic_api"
            / "generic_api_compatible_callbacks.json"
        ),
        "litellm/integrations/generic_api",
    ),
    (
        str(litellm_package_path / "litellm_core_utils" / "tokenizers"),
        "litellm/litellm_core_utils/tokenizers",
    ),
]
litellm_binaries = []

_LITELLM_DYNAMIC_COLLECTION_EXCLUDES = (
    "litellm.proxy",
    "litellm.integrations",
    "litellm.experimental_mcp_client",
    "litellm.a2a_protocol",
    "litellm.llms.anthropic.chat.guardrail_translation",
)


def _is_litellm_client_module(name: str) -> bool:
    return not any(
        name == prefix or name.startswith(f"{prefix}.")
        for prefix in _LITELLM_DYNAMIC_COLLECTION_EXCLUDES
    )


litellm_hiddenimports = [
    *collect_submodules("litellm", filter=_is_litellm_client_module),
    "litellm.litellm_core_utils.tokenizers",
]
loguru_datas, loguru_binaries, loguru_hiddenimports = [], [], []
pygments_datas, pygments_binaries, pygments_hiddenimports = [], [], []
pyside_datas, pyside_binaries, pyside_hiddenimports = [], [], []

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
build_provenance_file = PROJECT_ROOT / "build" / "debrief-build-provenance.json"
build_provenance_file.parent.mkdir(parents=True, exist_ok=True)
build_provenance_file.write_text(
    json.dumps(
        {
            "schema_version": 1,
            "product": "debrief",
            "version": APP_VERSION,
            "build": BUILD_NUMBER,
            "source_commit": SOURCE_COMMIT,
            "repository_commit": REPOSITORY_COMMIT,
            "delivery_kind": DELIVERY_KIND,
            "public_source_snapshot": bool(public_manifest),
        },
        indent=2,
        sort_keys=True,
    )
    + "\n",
    encoding="utf-8",
)
datas = [(str(build_provenance_file), ".")]

# schema.sql 必须打进去 —— DB.__init__ 要读它
schema_file = PROJECT_ROOT / "src" / "debrief" / "data" / "schema.sql"
if schema_file.exists():
    datas.append((str(schema_file), "debrief/data"))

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

# QtGui 会把虚拟键盘平台插件一并收集，后者又拖入整套 QML/Quick/Pdf。
# debrief 只使用 Widgets + Svg，且不提供触屏虚拟键盘，因此在完整依赖分析后移除这条可选链。
_QT_OPTIONAL_RUNTIME_PATTERNS = (
    "qtquick",
    "qtqml",
    "qtvirtualkeyboard",
    "qtpdf",
)


def _without_optional_qt_runtime(items):
    return [
        entry for entry in items
        if entry and not any(pattern in entry[0].replace("\\", "/").lower() for pattern in _QT_OPTIONAL_RUNTIME_PATTERNS)
    ]


a.binaries = _without_optional_qt_runtime(a.binaries)
a.datas = _without_optional_qt_runtime(a.datas)

pyz = PYZ(a.pure)
app_icon = PROJECT_ROOT / "assets" / "app_icon.png"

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
    icon=str(app_icon),
    target_arch=TARGET_ARCH,
    codesign_identity=CODESIGN_IDENTITY,
    entitlements_file=str(ENTITLEMENTS_FILE) if CODESIGN_IDENTITY else None,
)

worker_entry_script = str(PROJECT_ROOT / "installer" / "exercise_worker.py")
worker_a = Analysis(
    [worker_entry_script],
    pathex=[str(PROJECT_ROOT / "src")],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=["PySide6", "litellm", "PIL", "loguru", "pygments", "tiktoken"],
    noarchive=False,
    optimize=0,
)
worker_pyz = PYZ(worker_a.pure)
worker_is_onefile = sys.platform == "win32"
worker_exe = EXE(
    worker_pyz,
    worker_a.scripts,
    worker_a.binaries if worker_is_onefile else [],
    worker_a.datas if worker_is_onefile else [],
    [],
    exclude_binaries=not worker_is_onefile,
    name="debrief-exercise-worker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    target_arch=TARGET_ARCH,
    codesign_identity=CODESIGN_IDENTITY,
    entitlements_file=str(ENTITLEMENTS_FILE) if CODESIGN_IDENTITY else None,
)
worker_collect_binaries = [] if worker_is_onefile else worker_a.binaries
worker_collect_datas = [] if worker_is_onefile else worker_a.datas

coll = COLLECT(
    exe,
    worker_exe,
    a.binaries,
    a.datas,
    worker_collect_binaries,
    worker_collect_datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="debrief",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="debrief.app",
        version=APP_VERSION,
        icon=str(app_icon),
        bundle_identifier="ai.debrief.app",
        info_plist={
            "CFBundleName": "debrief",
            "CFBundleDisplayName": "debrief",
            "CFBundleShortVersionString": APP_VERSION,
            "CFBundleVersion": BUILD_NUMBER,
            "LSMinimumSystemVersion": "11.0",
            "NSDocumentsFolderUsageDescription": (
                "debrief 需要读取你选择的代码项目，用于生成项目记忆、代码证据和课程路线。"
            ),
            "NSDesktopFolderUsageDescription": (
                "debrief 需要读取你选择的代码项目，用于生成项目记忆、代码证据和课程路线。"
            ),
            "NSDownloadsFolderUsageDescription": (
                "debrief 需要读取你选择的代码项目，用于生成项目记忆、代码证据和课程路线。"
            ),
            # The console-mode exercise helper otherwise makes PyInstaller
            # mark the entire app bundle as background-only.
            "LSBackgroundOnly": False,
            "NSHighResolutionCapable": True,
        },
    )

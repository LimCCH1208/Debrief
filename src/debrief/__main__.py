"""debrief CLI 入口。"""
from __future__ import annotations

import argparse
import os
import platform
import sys
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger

from . import __version__
from .data.config_store import ConfigManager
from .data.db import DB
from .util.logger import setup_logger


def _default_user_data_dir() -> Path:
    override = os.environ.get("DEBRIEF_DATA_DIR")
    if override:
        return Path(override).expanduser()
    system = platform.system().lower()
    if system == "darwin":
        return Path.home() / "Library" / "Application Support" / "debrief"
    if system == "windows":
        return Path(os.environ.get("APPDATA") or Path.home()) / "debrief"
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "debrief"


def _ensure_private_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        path.chmod(0o700)


# Hotfix 2: 加 loguru file sink, 打包后也能落日志 (追 on_import_done / show_curriculum 链路)
_LOG_DIR = _default_user_data_dir()
try:
    _ensure_private_directory(_LOG_DIR)
    logger.add(str(_LOG_DIR / "debrief.log"), rotation="10 MB", retention=5, encoding="utf-8")
    logger.info("debrief 启动, log file: {}", _LOG_DIR / "debrief.log")
except Exception:
    # 极端环境 (权限/磁盘满) 静默, 不让日志故障阻塞启动
    pass


def _project_dir() -> Path:
    """开发模式: 源码根目录; 打包后: 用户平台数据目录作为可写数据目录."""
    if getattr(sys, "frozen", False):
        d = _default_user_data_dir()
        d.mkdir(parents=True, exist_ok=True)
        return d
    return Path(__file__).resolve().parent.parent.parent


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="debrief")
    p.add_argument(
        "--import", dest="import_path",
        help="启动时自动导入此项目目录（跳过拖入），用于自动化测试 / 一键复盘",
    )
    return p.parse_args(argv)


def _acquire_single_instance_lock(data_dir: Path):
    """Keep one process per user-data directory; dead-process locks recover automatically."""
    from PySide6.QtCore import QLockFile

    _ensure_private_directory(data_dir)
    lock = QLockFile(str(data_dir / "debrief.instance.lock"))
    lock.setStaleLockTime(0)
    return lock if lock.tryLock(0) else None


def main() -> int:
    args = _parse_args(sys.argv[1:])
    project_dir = _project_dir()
    load_dotenv(project_dir / ".env")
    setup_logger(project_dir / "temp" / "logs")

    logger.info("debrief 启动: {}", project_dir)
    if args.import_path:
        logger.info("自动导入项目: {}", args.import_path)

    config = ConfigManager(project_dir / "config.json")

    # Qt
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("debrief")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("debrief")
    instance_lock = _acquire_single_instance_lock(_default_user_data_dir())
    if instance_lock is None:
        logger.warning("debrief 已经在运行，本次重复启动已退出")
        return 0

    db = DB(project_dir / "temp" / "debrief.db")

    # Workflow B: 启动时把 assets/fonts/*.ttf 注册进 Qt 字体库
    # assets/fonts/ 不存在或为空时静默跳过, Qt 自动 fallback 到 theme.FONT_UI 里
    # 列的系统字体 (PingFang SC / Segoe UI / Microsoft YaHei UI 等).
    _fonts_dir = project_dir / "assets" / "fonts"
    if _fonts_dir.exists():
        for ttf in _fonts_dir.glob("*.ttf"):
            try:
                QFontDatabase.addApplicationFont(str(ttf))
            except Exception:
                pass

    # Hotfix 2: 直接 QFont(family, pointSize) 构造, 兼容性最强
    # 避免 setFamilies 在某些 PySide6 版本不工作 / Windows native menu 不接受 families 列表
    family = "PingFang SC" if platform.system().lower() == "darwin" else "Microsoft YaHei UI"
    app.setFont(QFont(family, 10))

    from .ui.main_window import MainWindow

    win = MainWindow(config, db)
    win.show()

    smoke_exit_ms = int(os.environ.get("DEBRIEF_SMOKE_EXIT_MS", "0") or 0)
    if smoke_exit_ms > 0:
        QTimer.singleShot(smoke_exit_ms, app.quit)

    if args.import_path:
        target = Path(args.import_path).resolve()
        # 延迟 200ms 让窗口先 paint, 再触发导入
        QTimer.singleShot(200, lambda: win.import_project(target))

    exit_code = 0
    try:
        while True:
            exit_code = app.exec()
            if win.shutdown_startup_workers():
                return exit_code
            logger.warning("后台任务尚未退出；保持数据库和主窗口存活，等待其收敛后再退出")
            win.show()
    finally:
        # shutdown_startup_workers has already confirmed that no worker can
        # still access this connection before the event loop is allowed to end.
        db.close()
        instance_lock.unlock()


if __name__ == "__main__":
    sys.exit(main())

"""debrief CLI 入口。"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger

from . import __version__
from .data.config_store import ConfigManager
from .data.db import DB
from .util.logger import setup_logger
from .util.platform_paths import (
    ensure_private_data_tree,
    ensure_private_directory,
    user_data_dir,
)


def _default_user_data_dir() -> Path:
    return user_data_dir()


def _ensure_private_directory(path: Path) -> None:
    ensure_private_directory(path)


def _project_dir() -> Path:
    """开发模式: 源码根目录; 打包后: 用户平台数据目录作为可写数据目录."""
    if os.environ.get("DEBRIEF_DATA_DIR") or getattr(sys, "frozen", False):
        d = _default_user_data_dir()
        _ensure_private_directory(d)
        return d
    return Path(__file__).resolve().parent.parent.parent


def _bundled_font_dirs() -> tuple[Path, ...]:
    """Return immutable font resources for source and frozen launches."""
    frozen_base = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and frozen_base:
        return (Path(frozen_base) / "assets" / "fonts",)
    return (Path(__file__).resolve().parents[2] / "assets" / "fonts",)


def _register_bundled_fonts(font_database) -> tuple[str, ...]:
    """Register bundled desktop fonts and return their Qt family names."""
    families: list[str] = []
    for font_dir in _bundled_font_dirs():
        if not font_dir.is_dir():
            continue
        for path in sorted(font_dir.iterdir()):
            if path.suffix.lower() not in {".otf", ".ttf", ".ttc"}:
                continue
            try:
                font_id = font_database.addApplicationFont(str(path))
            except Exception:
                logger.exception("应用字体注册失败: {}", path.name)
                continue
            if font_id < 0:
                logger.warning("应用字体注册失败: {}", path.name)
                continue
            for family in font_database.applicationFontFamilies(font_id):
                if family and family not in families:
                    families.append(family)
    return tuple(families)


def _preferred_ui_font_family(
    platform_name: str,
    available_families: set[str],
    fallback_family: str,
) -> str:
    system = (platform_name or "").lower()
    if system == "darwin":
        candidates = ("PingFang SC", ".AppleSystemUIFont", "Noto Sans CJK SC")
    elif system == "windows":
        candidates = (
            "Microsoft YaHei UI",
            "Microsoft YaHei",
            "Noto Sans CJK SC",
            "Segoe UI",
        )
    else:
        candidates = (
            "Noto Sans CJK SC",
            "Noto Sans SC",
            "DejaVu Sans",
            "Liberation Sans",
        )
    return next(
        (family for family in candidates if family in available_families),
        fallback_family,
    )


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="debrief")
    p.add_argument(
        "--import", dest="import_path",
        help="启动时自动导入此项目目录（跳过拖入），用于自动化测试 / 一键复盘",
    )
    p.add_argument("--qa-data-dir", help=argparse.SUPPRESS)
    p.add_argument("--runtime-budget-report", help=argparse.SUPPRESS)
    p.add_argument("--runtime-budget-warmup-ms", type=int, default=4000, help=argparse.SUPPRESS)
    p.add_argument("--runtime-budget-sample-ms", type=int, default=8000, help=argparse.SUPPRESS)
    p.add_argument("--qa-screenshot", help=argparse.SUPPRESS)
    p.add_argument("--qa-lesson-id", help=argparse.SUPPRESS)
    p.add_argument(
        "--qa-screenshot-timeout-ms",
        type=int,
        default=30000,
        help=argparse.SUPPRESS,
    )
    return p.parse_args(argv)


def _schedule_runtime_budget_report(app, win, args: argparse.Namespace) -> None:
    if not args.runtime_budget_report:
        return
    import resource

    from PySide6.QtCore import QTimer

    report_path = Path(args.runtime_budget_report).expanduser().resolve()
    warmup_ms = max(1000, int(args.runtime_budget_warmup_ms))
    sample_ms = max(2000, int(args.runtime_budget_sample_ms))
    state: dict[str, object] = {}

    def active_visual_timer_details() -> list[dict[str, object]]:
        details: list[dict[str, object]] = []
        for timer in win.findChildren(QTimer):
            if not timer.isActive():
                continue
            owner = timer.parent()
            details.append(
                {
                    "name": timer.objectName() or "unnamed",
                    "owner": owner.__class__.__name__ if owner is not None else "unknown",
                    "interval_ms": timer.interval(),
                    "single_shot": timer.isSingleShot(),
                }
            )
        return details

    def begin_sample() -> None:
        state["wall"] = time.monotonic()
        state["cpu"] = time.process_time()
        state["rss_start_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024
        state["application_state_start"] = app.applicationState().name
        state["active_visual_timer_details_start"] = active_visual_timer_details()
        QTimer.singleShot(sample_ms, finish_sample)

    def finish_sample() -> None:
        elapsed = max(0.001, time.monotonic() - float(state["wall"]))
        cpu_percent = (time.process_time() - float(state["cpu"])) / elapsed * 100.0
        rss_end_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024
        active_timer_details_start = list(
            state.get("active_visual_timer_details_start") or []
        )
        active_timer_details_end = active_visual_timer_details()
        active_timer_details = max(
            (active_timer_details_start, active_timer_details_end),
            key=len,
        )
        report = {
            "schema": 1,
            "mode": "native-foreground-motion-idle",
            "warmup_seconds": warmup_ms / 1000,
            "sample_seconds": round(elapsed, 3),
            "application_state_start": state["application_state_start"],
            "application_state_end": app.applicationState().name,
            "foreground_motion_forced": os.environ.get("DEBRIEF_RUNTIME_BUDGET_ACTIVE") == "1",
            "active_visual_timers": len(active_timer_details),
            "active_visual_timer_details": active_timer_details,
            "active_visual_timers_start": len(active_timer_details_start),
            "active_visual_timers_end": len(active_timer_details_end),
            "cpu_percent_one_core": round(cpu_percent, 3),
            "rss_start_mb": round(float(state["rss_start_mb"]), 3),
            "rss_peak_mb": round(rss_end_mb, 3),
            "rss_growth_mb": round(rss_end_mb - float(state["rss_start_mb"]), 3),
        }
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        app.quit()

    QTimer.singleShot(warmup_ms, begin_sample)


def _schedule_qa_screenshot(app, win, args: argparse.Namespace) -> None:
    """Capture the real imported course surface for packaged acceptance tests."""
    configured = str(args.qa_screenshot or "").strip()
    if not configured:
        return
    from PySide6.QtCore import QTimer

    destination = Path(configured).expanduser().resolve()
    deadline = time.monotonic() + max(1000, int(args.qa_screenshot_timeout_ms)) / 1000
    lesson_id = str(getattr(args, "qa_lesson_id", "") or "").strip()
    requested_lesson = False
    win.resize(1280, 820)

    def capture() -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        image = win.grab()
        if image.isNull() or not image.save(str(destination)):
            logger.error("QA screenshot capture failed: {}", destination)
            app.exit(4)
            return
        logger.info("QA screenshot captured: {}", destination)
        app.quit()

    def wait_for_course() -> None:
        nonlocal requested_lesson
        if time.monotonic() >= deadline:
            target = f"lesson {lesson_id}" if lesson_id else "course surface"
            logger.error("QA screenshot timed out before {} was ready", target)
            app.exit(3)
            return
        import_worker = getattr(win, "_import_worker", None)
        import_running = bool(
            import_worker is not None
            and getattr(import_worker, "isRunning", lambda: False)()
        )
        if (
            getattr(win, "_project_id", None) is not None
            and getattr(win, "_curriculum", None) is not None
            and not import_running
        ):
            if lesson_id:
                curriculum = win._curriculum
                known_lessons = {
                    str(getattr(spec, "id", "") or "")
                    for spec in getattr(curriculum, "skeleton", [])
                }
                if lesson_id not in known_lessons:
                    logger.error("QA lesson does not exist: {}", lesson_id)
                    app.exit(5)
                    return
                if not requested_lesson:
                    requested_lesson = True
                    win._curriculum_view.resume_course_lesson(lesson_id)
                detail = getattr(curriculum, "details", {}).get(lesson_id)
                if (
                    detail is None
                    or getattr(win._curriculum_view, "_active_lesson_id", None)
                    != lesson_id
                ):
                    QTimer.singleShot(50, wait_for_course)
                    return
                lesson_page = getattr(win._curriculum_view, "_lesson_page", None)
                if getattr(lesson_page, "_lesson_id", "") != lesson_id:
                    QTimer.singleShot(50, wait_for_course)
                    return
                beat_overlay = getattr(win._curriculum_view, "_beat_overlay", None)
                if (
                    beat_overlay is not None
                    and beat_overlay.isVisible()
                    and beat_overlay.is_blocking_beat()
                ):
                    beat_overlay.dismiss()
                    QTimer.singleShot(100, wait_for_course)
                    return
            QTimer.singleShot(250, capture)
            return
        QTimer.singleShot(50, wait_for_course)

    QTimer.singleShot(100, wait_for_course)


def _acquire_single_instance_lock(data_dir: Path):
    """Keep one process per user-data directory; dead-process locks recover automatically."""
    from PySide6.QtCore import QLockFile

    _ensure_private_directory(data_dir)
    lock = QLockFile(str(data_dir / "debrief.instance.lock"))
    lock.setStaleLockTime(0)
    return lock if lock.tryLock(0) else None


def _macos_bundle_for_executable(executable: Path) -> Path | None:
    for parent in executable.parents:
        if parent.suffix.lower() == ".app":
            return parent
    return None


def _macos_executable_for_pid(pid: int) -> Path | None:
    if pid <= 0:
        return None
    try:
        libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
        proc_pidpath = libproc.proc_pidpath
        proc_pidpath.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        proc_pidpath.restype = ctypes.c_int
        buffer = ctypes.create_string_buffer(4096)
        length = proc_pidpath(pid, buffer, len(buffer))
    except (AttributeError, OSError):
        return None
    if length <= 0:
        return None
    try:
        return Path(buffer.value.decode("utf-8"))
    except UnicodeDecodeError:
        return None


def _activate_existing_instance(data_dir: Path) -> bool:
    if platform.system().lower() != "darwin":
        return False
    from PySide6.QtCore import QLockFile

    lock = QLockFile(str(data_dir / "debrief.instance.lock"))
    try:
        pid, _hostname, _application = lock.getLockInfo()
    except (OSError, TypeError, ValueError):
        return False
    executable = _macos_executable_for_pid(int(pid))
    bundle = _macos_bundle_for_executable(executable) if executable else None
    if bundle is None:
        return False
    try:
        subprocess.Popen(
            ["/usr/bin/open", "-a", str(bundle)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return False
    return True


def main() -> int:
    args = _parse_args(sys.argv[1:])
    if args.qa_data_dir:
        os.environ["DEBRIEF_DATA_DIR"] = args.qa_data_dir
        os.environ["DEBRIEF_USE_KEYCHAIN"] = "0"
    if args.runtime_budget_report:
        os.environ["DEBRIEF_RUNTIME_BUDGET_ACTIVE"] = "1"
    project_dir = _project_dir()
    user_data_dir = _default_user_data_dir()
    instance_lock = _acquire_single_instance_lock(user_data_dir)
    if instance_lock is None:
        activated = _activate_existing_instance(user_data_dir)
        logger.warning(
            "debrief 已经在运行，本次重复启动已退出；已有窗口唤回={}",
            activated,
        )
        return 0
    if os.environ.get("DEBRIEF_DATA_DIR") or getattr(sys, "frozen", False):
        ensure_private_data_tree(project_dir)
    load_dotenv(project_dir / ".env")
    log_dir = project_dir / "temp" / "logs"
    setup_logger(log_dir)

    logger.info("debrief 启动: {} (logs: {})", project_dir, log_dir)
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

    try:
        db = DB.open_resilient(project_dir / "temp" / "debrief.db")
    except BaseException:
        instance_lock.unlock()
        raise

    bundled_font_families = _register_bundled_fonts(QFontDatabase)
    system = platform.system().lower()
    fallback_family = QFontDatabase.systemFont(
        QFontDatabase.SystemFont.GeneralFont
    ).family()
    family = _preferred_ui_font_family(
        system,
        set(QFontDatabase.families()),
        fallback_family,
    )
    app.setFont(QFont(family, 10))
    font_report_path = os.environ.get("DEBRIEF_FONT_REPORT", "").strip()

    from .ui.main_window import MainWindow

    win = MainWindow(config, db, restore_workspace=not bool(args.import_path))
    win.show()
    if font_report_path:
        from PySide6.QtGui import QFontInfo

        Path(font_report_path).write_text(
            json.dumps(
                {
                    "platform": system,
                    "selected_family": family,
                    "application_family": app.font().family(),
                    "window_family": win.font().family(),
                    "window_resolved_family": QFontInfo(win.font()).family(),
                    "shell_command_family": win._shell_commands.font().family(),
                    "bundled_families": list(bundled_font_families),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    _schedule_runtime_budget_report(app, win, args)
    _schedule_qa_screenshot(app, win, args)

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
            if smoke_exit_ms > 0:
                QTimer.singleShot(smoke_exit_ms, app.quit)
            win.show()
    finally:
        # shutdown_startup_workers has already confirmed that no worker can
        # still access this connection before the event loop is allowed to end.
        try:
            db.create_recovery_snapshot()
        except (OSError, sqlite3.Error):
            logger.exception("数据库恢复点写入失败；主数据库保持不变")
        db.close()
        if os.environ.get("DEBRIEF_DATA_DIR") or getattr(sys, "frozen", False):
            try:
                ensure_private_data_tree(project_dir)
            except OSError:
                logger.exception("本地学习数据权限收敛失败")
        instance_lock.unlock()


if __name__ == "__main__":
    sys.exit(main())

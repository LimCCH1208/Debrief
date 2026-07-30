"""PyInstaller 入口脚本 —— 仅用于打包后的 .exe 启动。

不直接拿 src/debrief/__main__.py 做 entry: PyInstaller 把它当顶层模块跑,
`from . import ...` 会炸。包一层做绝对 import。

新增 crash catcher: 把启动期异常写到平台用户数据目录/debrief/crash.log,
不然 windowed 模式下用户看不到任何错误。
"""
from __future__ import annotations

import os
import platform
import sys
import traceback
from pathlib import Path


def _crash_log_path() -> Path:
    override = os.environ.get("DEBRIEF_DATA_DIR")
    if override:
        base = Path(override).expanduser()
        base.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            base.chmod(0o700)
        return base / "crash.log"
    system = platform.system().lower()
    if system == "darwin":
        base = Path.home() / "Library" / "Application Support" / "debrief"
    elif system == "windows":
        base = Path(os.environ.get("APPDATA") or Path.home()) / "debrief"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "debrief"
    base.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        base.chmod(0o700)
    return base / "crash.log"


def _write_crash_log() -> None:
    path = _crash_log_path()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    if os.name != "nt":
        os.chmod(path, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        import datetime

        try:
            from debrief import __version__ as version
        except Exception:
            version = "unknown"
        f.write(f"\n=== {datetime.datetime.now().isoformat()} ===\n")
        f.write(f"debrief.version={version}\n")
        f.write(f"sys.frozen={getattr(sys, 'frozen', False)}\n")
        f.write(f"sys._MEIPASS={getattr(sys, '_MEIPASS', None)}\n")
        f.write(f"sys.executable={sys.executable}\n")
        f.write(f"sys.argv={sys.argv}\n")
        traceback.print_exc(file=f)


def _safe_main() -> int:
    try:
        if "--qa-data-dir" in sys.argv:
            index = sys.argv.index("--qa-data-dir")
            if index + 1 < len(sys.argv):
                os.environ["DEBRIEF_DATA_DIR"] = sys.argv[index + 1]
                os.environ["DEBRIEF_USE_KEYCHAIN"] = "0"
        if len(sys.argv) == 2 and sys.argv[1] == "--exercise-sandbox-smoke":
            from debrief.engine.exercise_sandbox import run_packaged_sandbox_smoke
            return run_packaged_sandbox_smoke()
        if len(sys.argv) == 2 and sys.argv[1] == "--exercise-sandbox-contract-smoke":
            from debrief.engine.exercise_sandbox import run_packaged_sandbox_contract_smoke
            return run_packaged_sandbox_contract_smoke()
        if len(sys.argv) == 2 and sys.argv[1] == "--quest-flow-smoke":
            from debrief.ui.quest_flow_smoke import run_packaged_quest_flow_smoke
            return run_packaged_quest_flow_smoke()
        if len(sys.argv) == 2 and sys.argv[1] == "--curriculum-cache-smoke":
            from debrief.engine.curriculum_cache_smoke import (
                run_packaged_curriculum_cache_smoke,
            )
            return run_packaged_curriculum_cache_smoke()
        if len(sys.argv) == 2 and sys.argv[1] == "--product-flow-smoke":
            from debrief.ui.product_flow_smoke import run_packaged_product_flow_smoke
            return run_packaged_product_flow_smoke()
        if len(sys.argv) == 2 and sys.argv[1] == "--live-model-flow-smoke":
            from debrief.core.live_model_flow_smoke import run_packaged_live_model_flow_smoke
            return run_packaged_live_model_flow_smoke()
        if len(sys.argv) == 2 and sys.argv[1] == "--live-model-flow-resume-smoke":
            from debrief.core.live_model_flow_smoke import run_packaged_live_model_resume_smoke
            return run_packaged_live_model_resume_smoke()
        if len(sys.argv) == 2 and sys.argv[1] == "--lesson-draft-save-smoke":
            from debrief.core.live_model_flow_smoke import (
                run_packaged_lesson_draft_save_smoke,
            )
            return run_packaged_lesson_draft_save_smoke()
        if len(sys.argv) == 2 and sys.argv[1] == "--lesson-draft-resume-smoke":
            from debrief.core.live_model_flow_smoke import (
                run_packaged_lesson_draft_resume_smoke,
            )
            return run_packaged_lesson_draft_resume_smoke()
        if len(sys.argv) == 3 and sys.argv[1] == "--credential-store-smoke":
            from debrief.data.credential_store_smoke import run_packaged_credential_store_smoke
            return run_packaged_credential_store_smoke(sys.argv[2])
        from debrief.__main__ import main
        return main()
    except SystemExit:
        raise
    except BaseException:
        try:
            _write_crash_log()
        except Exception:
            pass
        raise


if __name__ == "__main__":
    sys.exit(_safe_main())

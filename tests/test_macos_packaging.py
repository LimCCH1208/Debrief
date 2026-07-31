from __future__ import annotations

import os
from pathlib import Path
import subprocess

from PIL import Image


def test_macos_bundle_uses_repository_app_icon() -> None:
    icon_path = Path("assets/app_icon.png")
    assert icon_path.is_file()

    with Image.open(icon_path) as icon:
        assert icon.format == "PNG"
        assert icon.size == (1024, 1024)

    spec = Path("installer/debrief.spec").read_text(encoding="utf-8")
    assert 'app_icon = PROJECT_ROOT / "assets" / "app_icon.png"' in spec
    assert "icon=str(app_icon)" in spec


def test_character_teacher_assets_do_not_return_to_the_bundle() -> None:
    spec = Path("installer/debrief.spec").read_text(encoding="utf-8")

    assert not Path("assets/teachers").exists()
    assert "assets/teachers" not in spec
    assert "teacher_celebration" not in spec
    assert "teacher_profiles" not in spec


def test_macos_bundle_excludes_qt_developer_apps() -> None:
    spec = Path("installer/debrief.spec").read_text(encoding="utf-8")

    assert 'collect_all("PySide6")' not in spec
    assert "pyside_datas, pyside_binaries, pyside_hiddenimports = [], [], []" in spec
    assert '"PySide6.QtDesigner"' in spec
    assert '"PySide6.QtUiTools"' in spec
    assert '"PySide6.QtHelp"' in spec
    assert '"qtvirtualkeyboard"' in spec
    assert "a.binaries = _without_optional_qt_runtime(a.binaries)" in spec
    assert "a.datas = _without_optional_qt_runtime(a.datas)" in spec
    assert "model_prices_and_context_window_backup.json" in spec
    assert "anthropic_beta_headers_config.json" in spec
    assert '"containers" / "endpoints.json"' in spec
    assert '"generic_api_compatible_callbacks.json"' in spec
    assert '"litellm/integrations/generic_api"' in spec
    assert '"litellm/litellm_core_utils/tokenizers"' in spec
    assert '"litellm.litellm_core_utils.tokenizers"' in spec
    assert "def _is_litellm_client_module" in spec
    assert "_LITELLM_DYNAMIC_COLLECTION_EXCLUDES" in spec
    for unused_prefix in (
        "litellm.proxy",
        "litellm.integrations",
        "litellm.experimental_mcp_client",
        "litellm.a2a_protocol",
        "litellm.llms.anthropic.chat.guardrail_translation",
    ):
        assert f'"{unused_prefix}"' in spec
    assert 'name.startswith(f"{prefix}.")' in spec
    assert 'collect_submodules("litellm", filter=_is_litellm_client_module)' in spec
    assert 'collect_all("litellm")' not in spec
    assert 'collect_all("pygments")' not in spec


def test_macos_build_smoke_launches_the_frozen_bundle() -> None:
    build_script = Path("scripts/build-mac.sh").read_text(encoding="utf-8")
    entrypoint = Path("src/debrief/__main__.py").read_text(encoding="utf-8")
    launcher = Path("installer/launcher.py").read_text(encoding="utf-8")
    worker = Path("installer/exercise_worker.py").read_text(encoding="utf-8")
    spec = Path("installer/debrief.spec").read_text(encoding="utf-8")

    assert "uv venv --python 3.11 .venv" in build_script
    assert "uv sync --frozen --group dev" in build_script
    assert "uv pip install -e . pytest pyinstaller" not in build_script
    assert "/Users/" not in build_script
    assert "DEBRIEF_USE_KEYCHAIN=0" in build_script
    assert "DEBRIEF_SMOKE_EXIT_MS=1200" in build_script
    assert 'dist/debrief.app/Contents/MacOS/debrief"' in build_script
    assert "frozen LiteLLM generic API callback catalog is missing" in build_script
    assert 'os.environ.get("DEBRIEF_SMOKE_EXIT_MS", "0")' in entrypoint
    assert "QTimer.singleShot(smoke_exit_ms, app.quit)" in entrypoint
    assert '"--runtime-budget-report"' in entrypoint
    assert '"application_state_start"' in entrypoint
    assert '"foreground_motion_forced"' in entrypoint
    assert '"active_visual_timer_details"' in entrypoint
    assert '"active_visual_timers_start"' in entrypoint
    assert '"active_visual_timers_end"' in entrypoint
    assert '"cpu_percent_one_core"' in entrypoint
    assert '"--qa-data-dir" in sys.argv' in launcher
    assert 'os.environ["DEBRIEF_USE_KEYCHAIN"] = "0"' in launcher
    assert "win.import_project(target)" in entrypoint
    assert "win._import_project(target)" not in entrypoint
    assert 'sys.argv[1] == "--exercise-sandbox-smoke"' in launcher
    assert 'sys.argv[1] == "--quest-flow-smoke"' in launcher
    assert 'sys.argv[1] == "--product-flow-smoke"' in launcher
    assert 'sys.argv[1] == "--live-model-flow-smoke"' in launcher
    assert 'sys.argv[1] == "--live-model-flow-resume-smoke"' in launcher
    assert 'sys.argv[1] == "--credential-store-smoke"' in launcher
    assert 'scripts/run-live-model-flow-smoke.sh "$APP_EXECUTABLE"' in build_script
    live_model_gate = Path(
        "scripts/run-live-model-flow-smoke.sh"
    ).read_text(encoding="utf-8")
    assert '!= 9' in live_model_gate
    assert '"first_course_generation_recovery_verified"' in live_model_gate
    assert '"first_course_partial_stream_recovery_verified"' in live_model_gate
    assert '"first_lesson_truncated_json_recovery_verified"' in live_model_gate
    assert '"grade_rate_limit_recovery_verified"' in live_model_gate
    assert '"grade_timeout_recovery_verified"' in live_model_gate
    assert '"grade_authentication_recovery_verified"' in live_model_gate
    assert '"retry_authentication_recovery_verified"' in live_model_gate
    assert 'not report.get("real_project")' in live_model_gate
    assert '"00c-course-stream-recovered.png"' in live_model_gate
    assert '"01b2-lesson-json-recovered.png"' in live_model_gate
    assert "check-new-macos-crashes.py" in build_script
    assert "--process debrief-exercise-worker" in build_script
    assert "native-crash-gate.json" in build_script
    assert 'sys.argv[1] == "--run"' in worker
    assert "run_worker_file(sys.argv[2])" in worker
    assert 'sys.argv[1] == "--probe"' in worker
    assert "run_sandbox_probe_worker(sys.argv[2], int(sys.argv[3]))" in worker
    assert 'sys.argv[1] == "--node-run"' in worker
    assert 'sys.argv[1] == "--node-probe-run"' in worker
    assert "run_node_worker_file" in worker
    assert 'sys.argv[1] == "--run-to-files"' in worker
    assert 'sys.argv[1] == "--probe-to-files"' in worker
    assert 'name="debrief-exercise-worker"' in spec
    assert "worker_a.binaries" in spec
    assert 'worker_is_onefile = sys.platform == "win32"' in spec
    assert "exclude_binaries=not worker_is_onefile" in spec


def test_qa_package_runs_quest_flow_smoke_from_mounted_dmg() -> None:
    source = Path("scripts/package-mac-qa.sh").read_text(encoding="utf-8")
    idle_gate = Path("scripts/check-mac-app-idle.py").read_text(encoding="utf-8")
    quest_smoke = Path("src/debrief/ui/quest_flow_smoke.py").read_text(
        encoding="utf-8",
    )

    assert '"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --quest-flow-smoke' in source
    assert 'fail "mounted DMG quest flow smoke failed"' in source
    assert 'DEBRIEF_QA_QUEST_MOTION_DIR="$QUEST_MOTION_AUDIT_DIR"' in source
    assert '[[ -s "$QUEST_MOTION_AUDIT_DIR/report.json" ]]' in source
    assert '[[ -s "$QUEST_MOTION_AUDIT_DIR/06-settlement.png" ]]' in source
    assert '[[ -s "$QUEST_MOTION_AUDIT_DIR/07-next-quest-opened.png" ]]' in source
    assert "quest motion screenshot has no visible content" in quest_smoke
    assert '"visible_content_pixels": visible_content_pixels' in quest_smoke
    assert '"quest_motion_gate": true' in source
    assert '"quest_motion_audit_dir": "%s"' in source
    assert '"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --product-flow-smoke' in source
    assert 'fail "mounted DMG product flow smoke failed"' in source
    assert 'fail "mounted DMG credential-store write smoke failed"' in source
    assert 'fail "mounted DMG credential-store read smoke failed"' in source
    assert 'fail "mounted DMG credential-store delete smoke failed"' in source
    assert '"keychain_roundtrip_gate": true' in source
    assert '"keychain_gui_restart_gate": true' in source
    assert "DEBRIEF_QA_PREVIOUS_APP" in source
    assert 'PREVIOUS_APP="${DEBRIEF_QA_PREVIOUS_APP:-}"' in source
    assert '[[ -z "$PREVIOUS_APP" && -d "/Applications/debrief.app" ]]' in source
    assert '"$PREVIOUS_APP"' in source
    assert 'fail "mounted DMG cross-build credential-store smoke failed"' in source
    assert '"keychain_cross_build_gate": %s' in source
    assert ".venv/bin/python scripts/run_live_model_flow_smoke.py" in source
    assert '--project "$PWD"' in source
    assert '--audit-dir "$LIVE_MODEL_AUDIT_DIR"' in source
    assert "--native-credential-store" in source
    assert 'fail "mounted DMG real-project live model flow smoke failed"' in source
    assert '[[ -s "$LIVE_MODEL_AUDIT_DIR/backend-journey.json" ]]' in source
    assert source.count("DEBRIEF_USE_KEYCHAIN=0") >= 3
    assert "check-mac-app-idle.py" in source
    assert 'fail "installed app exceeded the idle power budget"' in source
    assert '"idle_power_gate": true' in source
    assert '"--runtime-budget-report"' in idle_gate
    assert '"--qa-data-dir"' in idle_gate
    assert '"native-foreground-motion-idle"' in idle_gate
    assert '"DEBRIEF_REDUCE_MOTION": "0"' in idle_gate
    assert '"QT_ACCESSIBILITY_REDUCE_MOTION": "0"' in idle_gate
    assert '"DEBRIEF_RUNTIME_BUDGET_ACTIVE": "1"' in idle_gate
    assert "env=environment" in idle_gate
    assert 'str(executable)' in idle_gate
    assert '"open", "-n", "-W"' not in idle_gate


def test_macos_build_refuses_to_replace_a_running_bundle() -> None:
    build_script = Path("scripts/build-mac.sh").read_text(encoding="utf-8")

    assert "lsof -t -a -c debrief" in build_script
    assert 'ps -p "$pid" -o command=' in build_script
    assert '"$PROCESS_COMMAND" == "$APP_EXECUTABLE"' in build_script
    assert '"$PROCESS_COMMAND" == "$APP_EXECUTABLE "*' in build_script
    assert "Quit that app before rebuilding" in build_script


def test_macos_qa_install_never_overwrites_a_running_frozen_bundle() -> None:
    install_script = Path("scripts/install-mac-qa-app.sh").read_text(encoding="utf-8")
    package_script = Path("scripts/package-mac-qa.sh").read_text(encoding="utf-8")

    assert 'DEST_APP="${DEBRIEF_INSTALL_APP:-/Applications/debrief.app}"' in install_script
    assert (
        'DATA_ROOT="${DEBRIEF_INSTALL_DATA_DIR:-$HOME/Library/Application Support/debrief}"'
        in install_script
    )
    assert 'lsof -t "$DEST_EXECUTABLE"' in install_script
    assert "ps -p" not in install_script
    assert "a live PyInstaller bundle must never be overwritten" in install_script
    assert 'LOCK_FILE="$DATA_ROOT/debrief.instance.lock"' in install_script
    assert 'LOCK_OWNER_PID="$(sed -n \'1p\' "$LOCK_FILE"' in install_script
    assert 'LOCK_OWNER_APP="$(sed -n \'2p\' "$LOCK_FILE"' in install_script
    assert 'kill -0 "$LOCK_OWNER_PID"' in install_script
    assert "another debrief bundle owns the production data lock" in install_script
    assert 'STAGED_APP="$DEST_PARENT/.debrief-build${SOURCE_BUILD}-installing.app"' in install_script
    assert 'mv "$DEST_APP" "$BACKUP_APP"' in install_script
    assert 'mv "$STAGED_APP" "$DEST_APP"' in install_script
    assert 'mv "$BACKUP_APP" "$DEST_APP"' in install_script
    assert "scripts/install-mac-qa-app.sh" in package_script


def test_macos_qa_install_rejects_a_live_backup_bundle_lock(tmp_path) -> None:
    source_app = tmp_path / "source.app"
    source_executable = source_app / "Contents" / "MacOS" / "debrief"
    source_executable.parent.mkdir(parents=True)
    source_executable.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    source_executable.chmod(0o755)
    (source_app / "Contents" / "Info.plist").write_text("", encoding="utf-8")

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    commands = {
        "uname": "#!/usr/bin/env bash\nprintf 'Darwin\\n'\n",
        "codesign": "#!/usr/bin/env bash\nexit 0\n",
        "plutil": (
            "#!/usr/bin/env bash\n"
            "if [[ \"$2\" == \"CFBundleIdentifier\" ]]; then\n"
            "  printf 'ai.debrief.app\\n'\n"
            "else\n"
            "  printf '9999\\n'\n"
            "fi\n"
        ),
    }
    for name, source in commands.items():
        path = fake_bin / name
        path.write_text(source, encoding="utf-8")
        path.chmod(0o755)

    data_root = tmp_path / "data"
    data_root.mkdir()
    owner = subprocess.Popen(["sleep", "30"])
    try:
        (data_root / "debrief.instance.lock").write_text(
            f"{owner.pid}\ndebrief\nlocal-host\n",
            encoding="utf-8",
        )
        env = os.environ.copy()
        env["PATH"] = f"{fake_bin}:{env['PATH']}"
        env["DEBRIEF_INSTALL_APP"] = str(tmp_path / "Applications" / "debrief.app")
        env["DEBRIEF_INSTALL_DATA_DIR"] = str(data_root)
        env["DEBRIEF_INSTALL_BACKUP_DIR"] = str(tmp_path / "backups")

        result = subprocess.run(
            ["bash", "scripts/install-mac-qa-app.sh", str(source_app)],
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    finally:
        owner.terminate()
        owner.wait(timeout=5)

    assert result.returncode == 1
    assert "another debrief bundle owns the production data lock" in result.stderr
    assert not (tmp_path / "Applications" / "debrief.app").exists()


def test_curriculum_onboarding_is_preloaded_with_the_course_surface() -> None:
    source = Path("src/debrief/ui/curriculum_view.py").read_text(encoding="utf-8")

    assert "from .onboarding_overlay import OnboardingOverlay, has_seen" in source
    method = source.split("def _maybe_show_onboarding", 1)[1].split("\n    def ", 1)[0]
    assert "from .onboarding_overlay import" not in method


def test_macos_accessibility_audit_targets_product_windows() -> None:
    audit = Path("tools/audit_macos_accessibility.swift").read_text(encoding="utf-8")

    assert "kAXFocusedWindowAttribute" in audit
    assert "kAXMainWindowAttribute" in audit
    assert "kAXWindowsAttribute" in audit
    assert "system menus are not a valid app audit" in audit
    assert "walk(root, depth: 0)" not in audit

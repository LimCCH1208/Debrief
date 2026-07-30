from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import stat
import subprocess
import sqlite3
import sys
import time
import types

import pytest


def test_single_instance_lock_is_scoped_to_the_data_directory(tmp_path) -> None:
    from debrief.__main__ import _acquire_single_instance_lock

    first = _acquire_single_instance_lock(tmp_path / "one")
    duplicate = _acquire_single_instance_lock(tmp_path / "one")
    independent = _acquire_single_instance_lock(tmp_path / "two")
    try:
        assert first is not None
        assert duplicate is None
        assert independent is not None
    finally:
        if first is not None:
            first.unlock()
        if independent is not None:
            independent.unlock()

    recovered = _acquire_single_instance_lock(tmp_path / "one")
    assert recovered is not None
    recovered.unlock()
    if os.name != "nt":
        assert stat.S_IMODE((tmp_path / "one").stat().st_mode) == 0o700


def test_duplicate_start_exits_before_config_credentials_or_database(
    monkeypatch, tmp_path,
) -> None:
    import debrief.__main__ as app_main

    monkeypatch.setattr(sys, "argv", ["debrief"])
    monkeypatch.setattr(app_main, "_project_dir", lambda: tmp_path)
    monkeypatch.setattr(app_main, "_default_user_data_dir", lambda: tmp_path)
    monkeypatch.setattr(
        app_main,
        "_acquire_single_instance_lock",
        lambda _path: None,
    )
    activated: list[Path] = []
    monkeypatch.setattr(
        app_main,
        "_activate_existing_instance",
        lambda path: activated.append(path) or True,
    )
    monkeypatch.setattr(
        app_main,
        "ensure_private_data_tree",
        lambda _path: pytest.fail("duplicate process traversed active user state"),
    )

    def unexpected_config(*_args, **_kwargs):
        pytest.fail("duplicate process touched config or credential storage")

    def unexpected_db(*_args, **_kwargs):
        pytest.fail("duplicate process opened the database")

    monkeypatch.setattr(app_main, "ConfigManager", unexpected_config)
    monkeypatch.setattr(app_main, "DB", unexpected_db)

    assert app_main.main() == 0
    assert activated == [tmp_path]


def test_macos_bundle_for_executable_finds_containing_app() -> None:
    from debrief.__main__ import _macos_bundle_for_executable

    executable = Path("/Applications/debrief-old.app/Contents/MacOS/debrief")

    assert _macos_bundle_for_executable(executable) == Path(
        "/Applications/debrief-old.app"
    )
    assert _macos_bundle_for_executable(Path("/usr/local/bin/debrief")) is None


def test_activate_existing_macos_instance_raises_locked_app(
    monkeypatch, tmp_path,
) -> None:
    import debrief.__main__ as app_main

    class FakeLock:
        def __init__(self, path: str) -> None:
            assert path == str(tmp_path / "debrief.instance.lock")

        def getLockInfo(self):
            return 4201, "host", "debrief"

    popen_calls: list[list[str]] = []
    monkeypatch.setattr(app_main.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        app_main,
        "_macos_executable_for_pid",
        lambda pid: (
            Path("/Applications/debrief-old.app/Contents/MacOS/debrief")
            if pid == 4201
            else None
        ),
    )
    monkeypatch.setattr(
        app_main.subprocess,
        "Popen",
        lambda command, **_kwargs: popen_calls.append(command),
    )
    monkeypatch.setattr("PySide6.QtCore.QLockFile", FakeLock)

    assert app_main._activate_existing_instance(tmp_path) is True
    assert popen_calls == [[
        "/usr/bin/open",
        "-a",
        "/Applications/debrief-old.app",
    ]]


def test_hidden_real_project_screenshot_arguments_are_parsed() -> None:
    from debrief.__main__ import _parse_args

    args = _parse_args([
        "--import",
        "/tmp/project",
        "--qa-screenshot",
        "/tmp/course.png",
        "--qa-lesson-id",
        "local_04",
        "--qa-screenshot-timeout-ms",
        "45000",
    ])

    assert args.import_path == "/tmp/project"
    assert args.qa_screenshot == "/tmp/course.png"
    assert args.qa_lesson_id == "local_04"
    assert args.qa_screenshot_timeout_ms == 45000


def test_importing_main_has_no_user_data_side_effects(tmp_path) -> None:
    data_dir = tmp_path / "import-only-data"
    env = os.environ.copy()
    env["DEBRIEF_DATA_DIR"] = str(data_dir)

    result = subprocess.run(
        [sys.executable, "-c", "import debrief.__main__"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert not data_dir.exists()


def test_source_main_respects_explicit_data_directory(monkeypatch, tmp_path) -> None:
    from debrief.__main__ import _project_dir

    data_dir = tmp_path / "source-data"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))

    assert _project_dir() == data_dir
    assert data_dir.is_dir()
    if os.name != "nt":
        assert stat.S_IMODE(data_dir.stat().st_mode) == 0o700


def test_source_main_completes_a_real_offscreen_startup(tmp_path) -> None:
    data_dir = tmp_path / "startup-data"
    env = os.environ.copy()
    env.update({
        "DEBRIEF_DATA_DIR": str(data_dir),
        "DEBRIEF_USE_KEYCHAIN": "0",
        "DEBRIEF_SMOKE_EXIT_MS": "100",
        "QT_QPA_PLATFORM": "offscreen",
    })

    result = subprocess.run(
        [sys.executable, "-m", "debrief"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        timeout=20,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert (data_dir / "temp" / "debrief.db").is_file()
    assert (data_dir / "temp" / "debrief.db.recovery.bak").is_file()
    if os.name != "nt":
        for root, _directory_names, file_names in os.walk(data_dir):
            root_path = Path(root)
            assert stat.S_IMODE(root_path.stat().st_mode) == 0o700
            for name in file_names:
                candidate = root_path / name
                if not candidate.is_symlink():
                    assert stat.S_IMODE(candidate.stat().st_mode) == 0o600


def test_smoke_exit_is_rearmed_while_startup_workers_are_draining() -> None:
    source = (Path(__file__).parents[1] / "src" / "debrief" / "__main__.py").read_text(
        encoding="utf-8"
    )

    assert source.count("QTimer.singleShot(smoke_exit_ms, app.quit)") == 2


def test_startup_keeps_the_pre_1041_database_location_when_root_copy_exists(
    tmp_path,
) -> None:
    data_dir = tmp_path / "rollback-compatible-data"
    data_dir.mkdir()
    root_copy = data_dir / "debrief.db"
    connection = sqlite3.connect(root_copy)
    connection.execute("CREATE TABLE withdrawn_copy (value TEXT NOT NULL)")
    connection.execute("INSERT INTO withdrawn_copy(value) VALUES ('leave untouched')")
    connection.commit()
    connection.close()
    before = root_copy.read_bytes()

    env = os.environ.copy()
    env.update({
        "DEBRIEF_DATA_DIR": str(data_dir),
        "DEBRIEF_USE_KEYCHAIN": "0",
        "DEBRIEF_SMOKE_EXIT_MS": "100",
        "QT_QPA_PLATFORM": "offscreen",
    })
    result = subprocess.run(
        [sys.executable, "-m", "debrief"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        timeout=20,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert root_copy.read_bytes() == before
    database = sqlite3.connect(data_dir / "temp" / "debrief.db")
    try:
        assert database.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='project'"
        ).fetchone() == (1,)
    finally:
        database.close()


def test_importing_router_does_not_eagerly_load_litellm() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import debrief.core.llm_router; print('litellm' in sys.modules)",
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


def test_current_database_opens_while_another_process_holds_a_write_reservation(tmp_path) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    DB(path).close()
    blocker = sqlite3.connect(path, timeout=0, isolation_level=None)
    blocker.execute("BEGIN EXCLUSIVE")
    started = time.perf_counter()
    reopened = None
    try:
        reopened = DB(path)
        assert time.perf_counter() - started < 0.5
        assert reopened.list_projects() == []
    finally:
        if reopened is not None:
            reopened.close()
        blocker.execute("ROLLBACK")
        blocker.close()


def test_packaged_crash_log_respects_isolated_data_directory(monkeypatch, tmp_path) -> None:
    launcher_path = Path(__file__).resolve().parents[1] / "installer" / "launcher.py"
    spec = importlib.util.spec_from_file_location("debrief_test_launcher", launcher_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "isolated"))

    assert module._crash_log_path() == tmp_path / "isolated" / "crash.log"
    if os.name != "nt":
        assert stat.S_IMODE((tmp_path / "isolated").stat().st_mode) == 0o700


def test_packaged_launcher_writes_private_versioned_crash_log(monkeypatch, tmp_path) -> None:
    launcher_path = Path(__file__).resolve().parents[1] / "installer" / "launcher.py"
    spec = importlib.util.spec_from_file_location("debrief_test_launcher_failure", launcher_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def fail() -> int:
        raise RuntimeError("startup exploded")

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "isolated"))
    monkeypatch.setitem(sys.modules, "debrief.__main__", types.SimpleNamespace(main=fail))

    with pytest.raises(RuntimeError, match="startup exploded"):
        module._safe_main()

    path = tmp_path / "isolated" / "crash.log"
    content = path.read_text(encoding="utf-8")
    from debrief import __version__

    assert f"debrief.version={__version__}" in content
    assert "RuntimeError: startup exploded" in content
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600

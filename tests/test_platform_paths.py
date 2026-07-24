from __future__ import annotations

import stat
from pathlib import Path

from debrief.util.platform_paths import (
    ensure_private_data_tree,
    ensure_private_directory,
    user_data_dir,
)


def test_user_data_dir_uses_native_macos_location() -> None:
    home = Path("/Users/debrief-user")

    assert user_data_dir(
        platform_name="Darwin",
        environment={},
        home=home,
    ) == home / "Library" / "Application Support" / "debrief"


def test_user_data_dir_uses_windows_roaming_appdata() -> None:
    appdata = Path("C:/Users/debrief-user/AppData/Roaming")

    assert user_data_dir(
        platform_name="Windows",
        environment={"APPDATA": str(appdata)},
        home=Path("C:/Users/debrief-user"),
    ) == appdata / "debrief"


def test_user_data_dir_uses_linux_xdg_location() -> None:
    xdg_data = Path("/home/debrief-user/.data")

    assert user_data_dir(
        platform_name="Linux",
        environment={"XDG_DATA_HOME": str(xdg_data)},
        home=Path("/home/debrief-user"),
    ) == xdg_data / "debrief"


def test_user_data_dir_override_is_identical_on_every_platform(tmp_path) -> None:
    override = tmp_path / "isolated-state"
    environment = {"DEBRIEF_DATA_DIR": str(override)}

    for platform_name in ("Darwin", "Windows", "Linux"):
        assert user_data_dir(
            platform_name=platform_name,
            environment=environment,
            home=tmp_path / "home",
        ) == override


def test_private_directory_is_restricted_on_posix(tmp_path) -> None:
    target = tmp_path / "state"

    assert ensure_private_directory(target, platform_name="Linux") == target
    assert target.stat().st_mode & 0o777 == 0o700


def test_private_data_tree_repairs_existing_state_without_following_links(
    tmp_path,
) -> None:
    target = tmp_path / "state"
    curriculum = target / "curriculum"
    curriculum.mkdir(parents=True)
    database_backup = target / "debrief.db.pre-build.bak"
    course_cache = curriculum / "curriculum_1.json"
    database_backup.write_text("database", encoding="utf-8")
    course_cache.write_text("course", encoding="utf-8")
    target.chmod(0o755)
    curriculum.chmod(0o755)
    database_backup.chmod(0o644)
    course_cache.chmod(0o644)

    outside = tmp_path / "outside.json"
    outside.write_text("outside", encoding="utf-8")
    outside.chmod(0o644)
    (target / "outside-link").symlink_to(outside)

    assert ensure_private_data_tree(target, platform_name="Linux") == target
    assert stat.S_IMODE(target.stat().st_mode) == 0o700
    assert stat.S_IMODE(curriculum.stat().st_mode) == 0o700
    assert stat.S_IMODE(database_backup.stat().st_mode) == 0o600
    assert stat.S_IMODE(course_cache.stat().st_mode) == 0o600
    assert stat.S_IMODE(outside.stat().st_mode) == 0o644


def test_private_data_tree_does_not_change_modes_on_windows(tmp_path) -> None:
    target = tmp_path / "state"
    target.mkdir()
    state_file = target / "curriculum.json"
    state_file.write_text("course", encoding="utf-8")
    target.chmod(0o755)
    state_file.chmod(0o644)

    ensure_private_data_tree(target, platform_name="Windows")

    assert stat.S_IMODE(target.stat().st_mode) == 0o755
    assert stat.S_IMODE(state_file.stat().st_mode) == 0o644

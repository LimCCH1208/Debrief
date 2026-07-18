from __future__ import annotations

from pathlib import Path

from debrief.util.platform_paths import ensure_private_directory, user_data_dir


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

"""Cross-platform writable paths for debrief user state."""
from __future__ import annotations

import os
import platform
from collections.abc import Mapping
from pathlib import Path


def user_data_dir(
    *,
    platform_name: str | None = None,
    environment: Mapping[str, str] | None = None,
    home: Path | None = None,
) -> Path:
    """Return the native per-user data directory without creating it."""
    env = os.environ if environment is None else environment
    override = env.get("DEBRIEF_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser()

    home_dir = Path.home() if home is None else Path(home)
    system = (platform_name or platform.system()).lower()
    if system == "darwin":
        return home_dir / "Library" / "Application Support" / "debrief"
    if system == "windows":
        return Path(env.get("APPDATA") or home_dir) / "debrief"

    xdg_data_home = env.get("XDG_DATA_HOME", "").strip()
    data_root = (
        Path(xdg_data_home).expanduser()
        if xdg_data_home
        else home_dir / ".local" / "share"
    )
    return data_root / "debrief"


def ensure_private_directory(path: Path, *, platform_name: str | None = None) -> Path:
    """Create a user-state directory and restrict it on POSIX systems."""
    path.mkdir(parents=True, exist_ok=True)
    if (platform_name or platform.system()).lower() != "windows":
        path.chmod(0o700)
    return path


def ensure_private_data_tree(
    path: Path,
    *,
    platform_name: str | None = None,
) -> Path:
    """Restrict existing user-state directories and files without following links."""
    path = ensure_private_directory(path, platform_name=platform_name)
    if (platform_name or platform.system()).lower() == "windows":
        return path

    for root, directory_names, file_names in os.walk(path, followlinks=False):
        root_path = Path(root)
        root_path.chmod(0o700)
        directory_names[:] = [
            name
            for name in directory_names
            if not (root_path / name).is_symlink()
        ]
        for name in directory_names:
            (root_path / name).chmod(0o700)
        for name in file_names:
            candidate = root_path / name
            if not candidate.is_symlink():
                candidate.chmod(0o600)
    return path

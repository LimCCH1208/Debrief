#!/usr/bin/env python3
"""Audit the tracked source snapshot intended for the public GitHub repository."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import fnmatch
import json
from pathlib import Path
import re
import subprocess
import tomllib


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "public-source.toml"

_FORBIDDEN_EXACT = {
    ".env",
    "config.json",
    "crash.log",
    "secrets.json",
}
_FORBIDDEN_SUFFIXES = {
    ".db",
    ".key",
    ".log",
    ".p12",
    ".p8",
    ".pem",
    ".sqlite",
    ".sqlite3",
}
_FORBIDDEN_PREFIXES = (
    ".codex-temp/",
    ".hermes/sessions/",
    "assets/agents/",
    "build/",
    "dist/",
    "temp/",
)
_REQUIRED_PATHS = {
    ".github/workflows/cross-platform-ci.yml",
    ".github/workflows/public-source-release.yml",
    "CONTRIBUTING.md",
    "README.md",
    "SECURITY.md",
    "THIRD_PARTY_ASSETS.md",
    "public-source.toml",
    "pyproject.toml",
    "scripts/check_public_source.py",
    "scripts/export_public_repository.py",
    "uv.lock",
}
_CREDENTIAL_PATTERNS = (
    re.compile(rb"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}\b"),
    re.compile(rb"\bghp_[A-Za-z0-9]{30,}\b"),
    re.compile(rb"\bgithub_pat_[A-Za-z0-9_]{30,}\b"),
    re.compile(rb"\bAKIA[A-Z0-9]{16}\b"),
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)
_MAC_HOME_PREFIX = "/Users/"
_WINDOWS_HOME_PREFIX = r"[A-Za-z]:\\Users\\"
_PRIVATE_PATH_PATTERNS = (
    re.compile(re.escape(_MAC_HOME_PREFIX) + r"(?!name(?:/|$)|user(?:/|$)|<user>(?:/|$))[^/\s`'\"]+"),
    re.compile(_WINDOWS_HOME_PREFIX + r"(?!name(?:\\|$)|user(?:\\|$)|<user>(?:\\|$))[^\\\s`'\"]+"),
)


@dataclass(frozen=True)
class PublicSourceConfig:
    exclude: tuple[str, ...]
    max_file_bytes: int


@dataclass(frozen=True)
class PublicSourceReport:
    source_commit: str
    tracked_files: int
    public_files: int
    excluded_files: int
    public_bytes: int
    largest_file: str
    largest_file_bytes: int
    license_present: bool
    source_dirty: bool
    violations: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def technical_ready(self) -> bool:
        return not self.violations

    @property
    def publish_ready(self) -> bool:
        return self.technical_ready and self.license_present and not self.source_dirty

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["technical_ready"] = self.technical_ready
        payload["publish_ready"] = self.publish_ready
        return payload


def _git(*args: str, root: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        check=check,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def load_config(path: Path = CONFIG_PATH) -> PublicSourceConfig:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    return PublicSourceConfig(
        exclude=tuple(str(item) for item in raw.get("exclude", ())),
        max_file_bytes=int(raw.get("max_file_bytes", 100 * 1024 * 1024)),
    )


def tracked_paths(root: Path = ROOT) -> tuple[Path, ...]:
    output = _git("ls-files", "-z", root=root).stdout
    return tuple(Path(item.decode("utf-8")) for item in output.split(b"\0") if item)


def is_excluded(path: Path, config: PublicSourceConfig) -> bool:
    normalized = path.as_posix()
    return any(fnmatch.fnmatchcase(normalized, pattern) for pattern in config.exclude)


def public_paths(root: Path = ROOT, config: PublicSourceConfig | None = None) -> tuple[Path, ...]:
    selected = config or load_config(root / "public-source.toml")
    return tuple(path for path in tracked_paths(root) if not is_excluded(path, selected))


def _source_dirty(root: Path, candidates: set[str]) -> bool:
    changed = _git("diff", "--name-only", "-z", "HEAD", root=root).stdout
    changed_paths = {
        item.decode("utf-8") for item in changed.split(b"\0") if item
    }
    return bool(changed_paths & candidates)


def audit_public_source(root: Path = ROOT) -> PublicSourceReport:
    config = load_config(root / "public-source.toml")
    tracked = tracked_paths(root)
    public = tuple(path for path in tracked if not is_excluded(path, config))
    public_names = {path.as_posix() for path in public}
    violations: list[str] = []
    warnings: list[str] = []
    total_bytes = 0
    largest_path = ""
    largest_size = 0

    missing = sorted(_REQUIRED_PATHS - public_names)
    if missing:
        violations.append(f"required public files are missing: {', '.join(missing)}")

    for relative in public:
        normalized = relative.as_posix()
        absolute = root / relative
        if not absolute.is_file():
            violations.append(f"tracked public path is not a regular file: {normalized}")
            continue
        size = absolute.stat().st_size
        total_bytes += size
        if size > largest_size:
            largest_path = normalized
            largest_size = size
        if size > config.max_file_bytes:
            violations.append(
                f"tracked file exceeds {config.max_file_bytes} bytes: {normalized} ({size})"
            )

        if (
            normalized in _FORBIDDEN_EXACT
            or relative.name in _FORBIDDEN_EXACT
            or relative.suffix.lower() in _FORBIDDEN_SUFFIXES
            or normalized.startswith(_FORBIDDEN_PREFIXES)
        ):
            violations.append(f"private runtime artifact is tracked: {normalized}")
            continue

        data = absolute.read_bytes()
        if any(pattern.search(data) for pattern in _CREDENTIAL_PATTERNS):
            violations.append(f"credential-like material is tracked: {normalized}")
        if normalized.startswith("tests/") or b"\0" in data:
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if any(pattern.search(text) for pattern in _PRIVATE_PATH_PATTERNS):
            violations.append(f"developer-specific home path is tracked: {normalized}")

    license_present = (root / "LICENSE").is_file()
    if not license_present:
        warnings.append("LICENSE is not selected; the snapshot is not publish-ready")
    if total_bytes > 100 * 1024 * 1024:
        warnings.append(f"public snapshot is larger than 100 MiB: {total_bytes} bytes")

    source_commit = _git("rev-parse", "HEAD", root=root).stdout.decode("ascii").strip()
    return PublicSourceReport(
        source_commit=source_commit,
        tracked_files=len(tracked),
        public_files=len(public),
        excluded_files=len(tracked) - len(public),
        public_bytes=total_bytes,
        largest_file=largest_path,
        largest_file_bytes=largest_size,
        license_present=license_present,
        source_dirty=_source_dirty(root, public_names),
        violations=tuple(sorted(set(violations))),
        warnings=tuple(warnings),
    )


def write_report(report: PublicSourceReport, output: Path | None) -> None:
    encoded = json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n"
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--allow-missing-license", action="store_true")
    parser.add_argument("--allow-dirty", action="store_true")
    args = parser.parse_args(argv)

    report = audit_public_source()
    write_report(report, args.output)
    if report.violations:
        return 1
    if report.source_dirty and not args.allow_dirty:
        return 1
    if not report.license_present and not args.allow_missing_license:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

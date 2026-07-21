from __future__ import annotations

import subprocess
from pathlib import Path

from scripts.check_build_source_clean import dirty_build_inputs


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _repository(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    source = root / "src" / "debrief" / "app.py"
    source.parent.mkdir(parents=True)
    source.write_text("VERSION = 1\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test User")
    _git(root, "add", "src/debrief/app.py")
    _git(root, "commit", "-qm", "initial")
    return root


def test_build_source_check_accepts_clean_inputs_and_unrelated_docs(tmp_path: Path) -> None:
    root = _repository(tmp_path)
    docs = root / "docs" / "audit.md"
    docs.parent.mkdir()
    docs.write_text("uncommitted evidence\n", encoding="utf-8")

    assert dirty_build_inputs(root, build_inputs=("src/debrief",)) == ()


def test_build_source_check_rejects_unstaged_packaged_input(tmp_path: Path) -> None:
    root = _repository(tmp_path)
    (root / "src" / "debrief" / "app.py").write_text("VERSION = 2\n", encoding="utf-8")

    assert dirty_build_inputs(root, build_inputs=("src/debrief",)) == (
        " M src/debrief/app.py",
    )


def test_build_source_check_rejects_staged_packaged_input(tmp_path: Path) -> None:
    root = _repository(tmp_path)
    (root / "src" / "debrief" / "app.py").write_text("VERSION = 2\n", encoding="utf-8")
    _git(root, "add", "src/debrief/app.py")

    assert dirty_build_inputs(root, build_inputs=("src/debrief",)) == (
        "M  src/debrief/app.py",
    )


def test_build_source_check_rejects_untracked_packaged_input(tmp_path: Path) -> None:
    root = _repository(tmp_path)
    (root / "src" / "debrief" / "new_module.py").write_text("VALUE = 1\n", encoding="utf-8")

    assert dirty_build_inputs(root, build_inputs=("src/debrief",)) == (
        "?? src/debrief/new_module.py",
    )


def test_mac_qa_package_runs_build_source_gate() -> None:
    root = Path(__file__).resolve().parents[1]
    source = (root / "scripts" / "package-mac-qa.sh").read_text(encoding="utf-8")

    assert 'SOURCE_CHECK_PYTHON="$PWD/.venv/bin/python"' in source
    assert 'SOURCE_CHECK_PYTHON="$(command -v python3 || true)"' in source
    assert '"$SOURCE_CHECK_PYTHON" scripts/check_build_source_clean.py' in source
    assert "Python 3 is required to verify packaged inputs" in source

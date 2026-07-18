from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_public_source",
    ROOT / "scripts" / "check_public_source.py",
)
assert SPEC and SPEC.loader
check_public_source = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = check_public_source
SPEC.loader.exec_module(check_public_source)


def test_public_source_configuration_excludes_internal_visual_evidence() -> None:
    config = check_public_source.load_config(ROOT / "public-source.toml")

    assert check_public_source.is_excluded(Path("docs/audits/build/screen.png"), config)
    assert check_public_source.is_excluded(Path("docs/design/old-review.md"), config)
    assert check_public_source.is_excluded(Path("tools/extract_teacher_portraits.py"), config)
    assert check_public_source.is_excluded(Path("tools/test_reports/ui/frame.png"), config)
    assert not check_public_source.is_excluded(Path("src/debrief/__main__.py"), config)
    assert not check_public_source.is_excluded(Path("docs/product/open_source_release_boundary.md"), config)


def test_current_public_source_has_no_technical_violations() -> None:
    report = check_public_source.audit_public_source(ROOT)

    assert report.technical_ready, report.violations
    assert not report.license_present
    assert not report.publish_ready
    assert report.public_files > 100
    assert report.excluded_files > 100
    assert report.public_bytes < 10 * 1024 * 1024
    assert report.largest_file_bytes < 100 * 1024 * 1024


def test_cross_platform_ci_runs_public_source_gate() -> None:
    workflow = (ROOT / ".github" / "workflows" / "cross-platform-ci.yml").read_text(
        encoding="utf-8"
    )

    assert "public-source" in workflow
    assert "scripts/check_public_source.py --allow-missing-license" in workflow
    assert "build/public-source-report.json" in workflow

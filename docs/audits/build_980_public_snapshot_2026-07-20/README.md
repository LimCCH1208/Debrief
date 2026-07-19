# Build 980 Public Snapshot Acceptance

Build 980 refreshes the independent public Git repository from the current
product commit after the Build 978 course-entry repair and the visual-QA
lifecycle correction. It is a public snapshot floor, not a replacement Mac
installation.

## Source boundary

- Source commit: `7bfbbf49a51d3d343568a50479ccbb1d356696f6`.
- Public snapshot: 240 files, 22,190,786 bytes.
- Excluded internal files: 1,001.
- Dirty public source state: false.
- Technical violations: none.
- Technical readiness: true.
- Publish readiness: false because no root SPDX license has been selected.

The exporter created an independent Git repository on `main` with commit
`82b1c5ce1169eda406c96c043dfda8ec24a2ae0b`. The exported repository remained
clean after dependency installation, tests, frozen build, product smoke, and
archive generation.

## Independent verification

The isolated repository completed:

1. `uv sync --frozen --group dev`
2. `QT_QPA_PLATFORM=offscreen uv run pytest -q`
3. `uv run pyinstaller installer/debrief.spec --noconfirm --clean`
4. `uv run python scripts/verify-cross-platform-bundle.py`
5. `uv run python scripts/package_cross_platform_qa.py`

Results:

- Full public test suite: `789 passed`.
- Frozen product flow: passed.
- Main executable and exercise worker: native arm64.
- Restorable unsigned QA archive: passed.
- Restored archive startup: passed.
- Preserved bundle symlinks: 123.
- QA archive size: 84,152,948 bytes.
- QA archive SHA-256:
  `20d368afdebbfb146174073d43c5b2ae687b6d881199de151067ea515fc2e0d1`.

The public Git bundle records complete history, passes `git bundle verify`,
clones into a fresh directory, and passes `git fsck --full`. The source tarball
contains `debrief/PUBLIC_SOURCE_MANIFEST.json`. The large source and QA
archives are deliberately not committed; this audit retains their checksums
and machine-readable reports.

## Remaining external evidence

This local acceptance does not replace the first GitHub-hosted Windows, macOS,
and Ubuntu matrix run. Publication remains prohibited until the project owner
selects a license. Developer ID signing, Apple notarization, and a real paid
provider request remain separate credential-bound release checks.

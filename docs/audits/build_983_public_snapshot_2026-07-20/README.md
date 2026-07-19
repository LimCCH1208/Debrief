# Build 983 Public Snapshot Acceptance

Build 983 refreshes the independent public Git repository after the retired
character-teacher tooling was removed. This is a public-source acceptance
floor, not a replacement installation of the Mac app.

## Source boundary

- Source commit: `cd2e546caa0ee4a3bfd6da4def0f324ebb0ad1bb`.
- Public source manifest: 240 files, 22,192,530 bytes.
- Excluded internal files: 1,006.
- Dirty public source state: false.
- Technical violations: none.
- Technical readiness: true.
- Publish readiness: false because no root SPDX license has been selected.
- Materialized public build floor: 983.

The exporter created an independent Git repository on `main` with commit
`f60bb099032735534a1370d2f942aab96145ef5a`. The exported repository remained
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

- Full public test suite: `791 passed`.
- Frozen product flow: passed.
- Main executable and exercise worker: native arm64.
- Restorable unsigned QA archive: passed.
- Restored archive startup: passed.
- Preserved bundle symlinks: 123.
- QA archive size: 84,153,682 bytes.
- QA archive SHA-256:
  `95762752ef5c5d9ff0b349e31e47b2f5c49a79522aa5416469a0171479e34621`.

The public Git bundle records complete history, verifies successfully, clones
into a fresh directory, and passes `git fsck --full`.

- Git bundle SHA-256:
  `c40b4326979915666f358d18fbce31cf46bdcbda1c303f6c11ed835b05b876e3`.
- Source tar SHA-256:
  `5fb2d46cb58a47d51f90416c7860bdcf4f4391a319e3370817bbb3c8b8f47670`.
- Public manifest SHA-256:
  `09bbe490e3bf7a4b2547c94917dcd403ef4b1eaedeb1f87c35fcf34bb2ce2c00`.

The large source and QA archives are deliberately not committed; this audit
retains their checksums and reproducible commands.

## Remaining external evidence

This local acceptance does not replace the first GitHub-hosted Windows, macOS,
and Ubuntu matrix run. Publication remains prohibited until the project owner
selects a license. Developer ID signing, Apple notarization, and a real paid
provider request remain separate credential-bound release checks.

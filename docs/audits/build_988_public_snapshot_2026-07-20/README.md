# Build 988 Public Snapshot Acceptance

Build 988 refreshes the independent public Git repository after the SQLite
foreign-key gate and Build 987 local QA delivery. It is a source-release
acceptance floor, not permission to publish without a license.

## Source Boundary

- Source commit: `ae1c34fcf57f8526fcacaa257a4b930b91ac7321`.
- Independent public commit: `98f49106b11d5f58d37f1aa4fec42048f3786329`.
- Source manifest: 240 public files, 1,014 excluded files, 22,195,992 bytes.
- Exported repository: 241 tracked files including the generated manifest.
- Materialized public build floor: `988`.
- Technical violations: none.
- Technical readiness: true.
- Publish readiness: false because no root SPDX license has been selected.

## Independent Verification

The clean exported repository completed:

1. `uv sync --frozen --group dev`
2. `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q`
3. `DEBRIEF_BUILD_NUMBER=988 DEBRIEF_TARGET_ARCH=arm64` PyInstaller build
4. `scripts/verify-cross-platform-bundle.py`
5. `scripts/package_cross_platform_qa.py`

Results:

- Full public test suite: `801 passed`.
- Main executable and exercise worker: native arm64.
- Frozen product flow: passed.
- Restorable unsigned QA archive: passed.
- Restored archive startup: passed.
- Preserved bundle symlinks: 123.
- QA archive size: 84,152,497 bytes.
- QA archive SHA-256:
  `e693b64d5851ea79ae708b45dcad3317f165d6645838c37560d6961784439c92`.

The public Git bundle records complete history, verifies successfully, clones
into a new repository, and passes `git fsck --full` at the same commit.

- Git bundle SHA-256:
  `b0ee460db8609e4baf99647afb64f7e94a4e16f00c8ac4d16362ec741c56c0b4`.
- Source tar SHA-256:
  `54333a0d38ed059c03e995e5cc26ac002b9dd095824842af455d922a8de8d131`.
- Public manifest SHA-256:
  `b2115f10432c3c94b21e32b53930571fc457478b966e6ec18b7b845aa7eb4175`.

The large source, bundle, and QA archives are not committed. This audit keeps
their hashes and the generated machine-readable reports.

## Remaining External Evidence

This local acceptance does not replace the first GitHub-hosted Windows, macOS,
and Ubuntu matrix run. Publication remains prohibited until the project owner
selects a license. Developer ID signing, Apple notarization, visible installed
App click-through, and a real paid-provider request remain separate gates.

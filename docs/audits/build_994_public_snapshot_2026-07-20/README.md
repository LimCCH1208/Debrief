# Build 994 Public Snapshot Acceptance

Build 994 refreshes the independent public Git repository after the structured
outbound-privacy fix and the current Grok security recheck. It is a verified
local source-release snapshot, not permission to publish without a license.

## Source Boundary

- Source commit: `7911829454e54b58fbf1ace882688810b7dafe40`.
- Independent public commit: `7a26f86f916c25ab49594ac2cb5697322d7fb1fc`.
- Source manifest: 240 public files, 1,031 excluded files, 22,198,991 bytes.
- Exported repository: 241 tracked files including the generated manifest.
- Materialized public build floor: `994`.
- Technical violations: none.
- Technical readiness: true.
- Publish readiness: false because no root SPDX license has been selected.

The exported source includes the current exact-endpoint consent gate,
recursive structured-message redaction, Git project-discovery isolation,
SQLite WAL and foreign-key enforcement, Linux Bubblewrap support, and Windows
AppContainer implementation. Internal audits, design working files, runtime
data, and screenshot corpora remain outside the public boundary.

## Independent Verification

The clean exported repository completed:

1. `uv sync --frozen --group dev`
2. `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q`
3. `DEBRIEF_BUILD_NUMBER=994 DEBRIEF_TARGET_ARCH=arm64` PyInstaller build
4. `scripts/verify-cross-platform-bundle.py`
5. `scripts/package_cross_platform_qa.py`

Results:

- Full public test suite: `802 passed`.
- Main executable and exercise worker: native arm64.
- Frozen product flow: passed.
- Restorable unsigned QA archive: passed.
- Restored archive startup: passed.
- Preserved bundle symlinks: 123.
- QA archive size: 84,154,822 bytes.
- QA archive SHA-256:
  `f6f7d3f85e54c2a6a9b2bee38a0d9acfd84e1ca7dece2f3e9caba5100e69bfe0`.

The public Git bundle records complete history, verifies successfully, clones
into a new repository at the same commit, and passes `git fsck --full`.

- Git bundle SHA-256:
  `92856ae8e7044e3fbff4b98a550d59c9db39f359f699dbae84e79ba2bfb524a5`.
- Source tar SHA-256:
  `f09254ce990c4d382d5e307252d4cb15f9d0b066eff46557afd7afbce2c6bc0d`.
- Public manifest SHA-256:
  `8c5d487a68b588b5325382dd8d3e8e363d021461248de70e7e173c1121d59a35`.

The large source, bundle, and QA archives are not committed. This audit keeps
their hashes and generated machine-readable reports.

## Remaining External Evidence

This local acceptance does not replace the first GitHub-hosted Windows,
macOS, and Ubuntu matrix run. Publication remains prohibited until the project
owner selects a license. Developer ID signing, Apple notarization, visible
installed-App click-through, and a real paid-provider request remain separate
gates.

# Build 972 Public Snapshot Acceptance

This audit proves that the product state installed as Mac Build 971 can still
be exported as a self-contained public repository and rebuilt without relying
on files excluded from the open-source boundary. Build 972 is the public
snapshot floor derived from the current source history; it is not a replacement
Mac installation.

## Source boundary

- Source commit: `337a2e55411c59414823374d29b5c953742dab28`.
- Public snapshot: 240 files, 22,184,517 bytes.
- Excluded internal files: 979.
- Dirty source state: false.
- Technical violations: none.
- Technical readiness: true.
- Publish readiness: false, solely because the project owner has not selected
  a root SPDX license.

The exporter initialized an independent Git repository and committed the exact
snapshot. The exported repository remained clean after dependency installation,
tests, frozen build, product smoke, and archive verification.

## Independent build

The isolated repository ran the same commands used by the hosted workflow:

1. `uv sync --frozen --group dev`
2. `QT_QPA_PLATFORM=offscreen uv run pytest -q`
3. `uv run pyinstaller installer/debrief.spec --noconfirm --clean`
4. `uv run python scripts/verify-cross-platform-bundle.py`
5. `uv run python scripts/package_cross_platform_qa.py`

Results:

- Full public test suite: `783 passed`.
- Frozen Mac product flow: passed.
- Main executable and exercise worker: native arm64.
- Restorable unsigned QA archive: passed.
- Restored archive startup: passed.
- Preserved bundle symlinks: 123.
- Archive size: 84,152,831 bytes.
- Archive SHA-256:
  `b9ddd425417758c2bf9f5713b41891daa33d0987ae0f2d9668d67a3a8be7b1b2`.

The large QA archive is intentionally not committed. This directory retains
the public-source report, exact source manifest, archive report, and checksum.

## Remaining external evidence

This local acceptance cannot replace the first GitHub-hosted Windows, macOS,
and Ubuntu matrix run. Public publication also remains prohibited until the
owner chooses a license. Developer ID signing, Apple notarization, and a paid
provider request are separate release credentials and are not claimed here.

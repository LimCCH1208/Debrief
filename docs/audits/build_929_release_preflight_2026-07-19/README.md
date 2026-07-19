# Build 929 release preflight audit

Date: 2026-07-19

## Change

`scripts/release-mac.sh --preflight` now accepts `DEBRIEF_READINESS_PYTHON` and verifies Python 3.11 plus `tomllib` before loading the readiness checker. A clean release worktree can therefore reuse the repository's locked interpreter instead of falling back to an older system Python and exposing an internal traceback.

An incompatible interpreter now fails with one actionable message and no traceback.

## Verification

- Release-specific tests: `33 passed`
- Full suite: `765 passed`
- Shell syntax: `bash -n scripts/release-mac.sh` passed
- Clean detached worktree at `2890686d1870989c93ae67cf73d498861871a8ef` exercised the real override path

The clean-worktree preflight reports:

- Local build readiness: ready
- Native macOS arm64 host, commands, version, Build 929, Git commit, and clean worktree: passed
- Signed release readiness: blocked only by missing Developer ID identity and authenticated notary profile
- Hosted release readiness: blocked by missing Git origin

The public-source audit reports 236 public files, 5,698,692 bytes, zero violations, `technical_ready: true`, and `publish_ready: false` only because no source license has been selected.

## Evidence

- `macos-release-readiness.json`
- `public-source-report.json`

No Developer ID value, certificate content, notary credential, API key, or Git remote URL is recorded in these artifacts.

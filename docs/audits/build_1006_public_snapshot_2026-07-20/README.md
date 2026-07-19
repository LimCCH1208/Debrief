# Build 1006 public-source snapshot

Build 1006 refreshes the independently restorable public-source QA snapshot
from main-repository commit `e4c948d87e6cbb90c5b9dd6c0244f28496f6559f`.
It is a technical publication candidate only: the project owner has not yet
selected an SPDX license, so the snapshot is not represented as freely
redistributable or publish-ready.

## Source boundary

- 1,363 tracked files inspected;
- 243 files included in the public snapshot;
- 1,120 internal files excluded;
- 0 policy violations;
- source subset clean even though unrelated internal audit files remain in the
  day-to-day worktree;
- public build floor advanced to 1006;
- exported repository commit: `d2e59e046c28d27bec2eff3d270b69bc9b203db1`.

The export contains the application, tests, cross-platform workflows,
packaging scripts, public product/research documentation, bundled font license,
and the new clean-commit Mac artifact entry. It excludes user state, internal
visual audits, generated reports, local credentials, and private Agent assets.

## Independent verification

All checks ran inside the exported repository rather than against the source
worktree:

- frozen Python 3.11 dependency sync succeeded;
- complete suite: 812 passed;
- PyInstaller desktop App and exercise worker built successfully;
- frozen product flow, course quest, sandbox contract, model discovery,
  deterministic generation, 503 recovery, repair, and restart/resume passed;
- unsigned Mac QA archive was extracted and started again;
- restored archive retained 123 runtime symlinks;
- exported repository remained Git-clean after verification;
- Git bundle and source tar checksums passed;
- Git bundle cloned into a second directory and passed `git fsck --full`.

## Artifacts

The internal QA delivery directory is
`dist/public-source-qa/build-1006/` and contains:

- `debrief-public-source.bundle` (15,768,344 bytes);
- `debrief-public-source.tar.gz` (15,673,512 bytes);
- `debrief-macos-arm64-unsigned-qa.zip` (84,155,078 bytes);
- `PUBLIC_SOURCE_MANIFEST.json` and portable `SHA256SUMS`.

The Mac QA archive SHA-256 is
`9667a166d1a99247e515ef88b9e30f0feabe45b475ec5f34e4f7e4e082533b86`.

## Remaining boundary

Publication still requires an owner-selected SPDX license and a real GitHub
remote. Windows and Linux implementations and hosted workflows are present,
but only GitHub's native Windows and Ubuntu runners can provide the outstanding
platform-specific sandbox and packaging evidence.

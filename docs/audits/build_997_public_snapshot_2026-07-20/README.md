# Build 997 public snapshot acceptance

Build 997 refreshes the independent public Git repository after the current
course palette and action-anchor delivery. It is a verified local source
snapshot, not permission to publish without a license.

## Source boundary

- Source commit: `8ba296ec511408de7fdb3c306e3bba3c04e4c556`.
- Independent public commit: `434f07fff25721fff1ff5cbee7fdbc9c65c1bc62`.
- Source manifest: 240 public files, 1,047 excluded files, 22,199,504 bytes.
- Exported repository: 241 tracked files including the generated manifest.
- Materialized public build floor: `997`.
- Technical violations: none.
- Technical readiness: true.
- Publish readiness: false because no root SPDX license has been selected.

The exported repository excludes internal audits, design working files, runtime
data, and screenshot corpora. Its `curriculum_view.py` is byte-identical to the
current source, so the restrained palette and visible primary action glyph are
present in the public snapshot rather than only in the installed Mac bundle.

## Independent verification

The clean exported repository completed:

1. Frozen dependency synchronization in a new virtual environment.
2. Full source suite: `802 passed`.
3. Native arm64 PyInstaller build at Build 997.
4. Frozen startup, sandbox contract, quest flow, five-route product flow,
   deterministic model relay, injected `503` recovery, and separate-process
   course resume.
5. Native crash gate for `debrief` and `debrief-exercise-worker`.
6. Cross-platform bundle verifier and restorable unsigned QA archive.

The restored QA archive started successfully and preserved all 123 bundle
symlinks.

- QA archive size: `84,155,110` bytes.
- QA archive SHA-256:
  `189f5d8c1847a47739451cccc39223ad3ef54940e95c5d0ea65e9dc79b8c1339`.

## Repository recovery

The public Git bundle records complete history, verifies successfully, clones
to the same commit, and passes `git fsck --full`. The source tar is generated
from the independent public commit rather than the private working tree.

- Git bundle SHA-256:
  `af7c27cd00f376829fd34374ce4e8dd8ab40eba6f63432616a3455e172b5c133`.
- Source tar SHA-256:
  `f73a40dae668dcd60af91620fa758f6e5dc62334b7fd6e933768761f233c7315`.
- Public manifest SHA-256:
  `57201e4027c92f729a968bce0c6fb9396e4f7265a469c289caf866736ad4542a`.

The source, bundle, and QA archives remain outside Git history. This audit keeps
their hashes and generated machine-readable reports.

## Current visual surface

![Build 997 public course route](course-route.png)

## Remaining external evidence

This local acceptance does not replace the first GitHub-hosted Windows, macOS,
and Ubuntu matrix run. Publication remains prohibited until the project owner
selects a license. Developer ID signing, Apple notarization, visible installed
App click-through, and a real paid-provider request remain separate gates.

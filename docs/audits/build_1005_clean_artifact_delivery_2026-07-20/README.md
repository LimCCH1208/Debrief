# Build 1005 clean-commit Mac delivery

Build 1005 proves that a dirty day-to-day workspace no longer has to be
manually rearranged before producing a provenance-bound Mac artifact.
`scripts/build-clean-mac-artifact.sh qa HEAD` built exact commit
`af7fec0b390eea32c069bfc249078d1af25cf9f8` in a temporary detached worktree,
created a fresh Python 3.11 environment, ran the existing package gates,
exported all evidence, verified the exported checksum, and removed the
worktree automatically.

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1005-arm64-local-qa.dmg`
- Size: 84,283,392 bytes
- SHA-256: `780381c2fb69ec692f728022efc4d9fb342e8032559d916c38320edaf9c2ffbc`
- Architecture: arm64
- Signature: ad-hoc local QA
- Notarized: no
- Complete clean-worktree test suite: 812 passed

The `.sha256` sidecar now contains only the DMG basename, rather than a
temporary worktree path. The clean export command runs `shasum -c` against the
copied artifact before reporting success. The same portable checksum contract
is applied to the Developer ID release path.

## Package acceptance

- frozen desktop App and independent exercise worker built successfully;
- mounted exercise sandbox, quest flow, product flow, deterministic model
  relay, 503 recovery, repair exercise, and separate-process resume passed;
- isolated install and reinstall preserved user data;
- foreground motion idle CPU was 3.885% of one core;
- RSS peak was 290.672 MB with 0 MB growth;
- no new native crash report for `debrief` or `debrief-exercise-worker`.

## Installed acceptance

The DMG was verified again after export and installed at
`/Applications/debrief.app`. The installed App reports `CFBundleVersion=1005`
and passes the exercise, quest, product-flow, isolated-startup, and native
crash gates.

The repeatable real-state gate launched the installed App for eight seconds
against an isolated copy of the current 372 MB state directory with Keychain
disabled and network denied by Seatbelt:

- 9 Agent providers and 11 projects discovered in 0.122 seconds;
- source database unchanged;
- copied database unchanged;
- exit code 0 with no residual process;
- native crash gate passed.

## Evidence

- `delivery-summary.json`: compact acceptance result;
- `artifacts/`: portable checksum, manifest, performance, and package crash
  evidence;
- `installed-smoke/`: final installed-App smoke evidence;
- `real-state/`: immutable source/copy fingerprints and bounded launch report.

## Remaining boundary

This remains an unsigned local-QA build. Developer ID signing, Apple
notarization, SPDX license selection, a GitHub-hosted three-platform run, a
paid-provider request, and the locked-screen physical pointer walkthrough are
still external acceptance boundaries.

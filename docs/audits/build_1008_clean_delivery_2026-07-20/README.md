# Build 1008 clean Mac delivery

Date: 2026-07-20

## Artifact

- Source commit: `279db52bab87ca4d8266accd7084c29e76c73653`
- Artifact: `dist/qa/debrief-0.1.0-1008-arm64-local-qa.dmg`
- Size: `84,288,512` bytes
- SHA-256: `e62d0ee66773533634efdd982a3d042e3b20a244900f9f573855220aa4beed38`
- Bundle: `ai.debrief.app`, version `0.1.0`, build `1008`, arm64
- Signature: ad-hoc local QA; not notarized

The artifact was built from a detached clean worktree with a fresh locked Python
environment. Uncommitted screenshots and unrelated audit directories in the
main worktree were not part of the build.

## Clean build gates

- Fresh dependency sync completed from `uv.lock`.
- Full suite: `813 passed in 44.89s` inside the clean worktree.
- PyInstaller produced arm64 application and exercise-worker executables.
- DMG CRC and exported SHA-256 verification passed.
- Mounted-image and copied-install exercise sandbox smokes passed.
- Quest flow and five-route product flow smokes passed.
- Deterministic model flow, relay evidence, injected `503` recovery, and
  separate-process learning resume passed.
- No new native crash report was recorded for `debrief` or
  `debrief-exercise-worker`.
- Foreground-motion idle gate passed at `2.436%` of one core, `290.062 MB` peak
  RSS, and `0 MB` RSS growth.

## Installed application

Build 1008 replaced the prior local QA app at `/Applications/debrief.app` after
the incoming copy passed build-number and deep-signature checks. The previous
app is retained at:

`/private/tmp/debrief-build1005-backup.ULoWnS/debrief.app`

The installed app independently passed exercise sandbox, quest, product-flow,
and deterministic live-model smokes. A separate isolated startup then produced
no `crash.log`, native crash report, or residual process.

## Real-state compatibility

The installed app was run against a private copy of the current user state with
external network denied and Keychain access disabled:

- state size at the previous gate: approximately `372 MB`;
- `9` provider families and `11` projects discovered in `0.114s`;
- source database unchanged;
- copied database unchanged;
- network denied by Seatbelt;
- no residual process or native crash.

## Evidence

- `artifact-manifest.json`
- `idle-power.json`
- `package-native-crash-gate.json`
- `installed-native-crash-gate.json`
- `real-state-report.json`

## Remaining release boundaries

This is intentionally a local QA artifact. Gatekeeper rejects it because it has
no Developer ID identity or Apple notarization ticket. Public release still
requires a real Developer ID Application identity and notary profile, an SPDX
license decision, a GitHub remote with native Windows/macOS/Linux hosted runs,
and a user-owned provider credential for one metered official-provider check.
The locked desktop also prevented a fresh physical-pointer walkthrough; the
same current UI was verified by isolated rendering and packaged flow smokes.

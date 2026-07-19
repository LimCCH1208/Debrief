# Build 1010 modern macOS image cleanup

Date: 2026-07-20

## Problem

The QA and release pipelines still detached mounted disk images with
`hdiutil detach`. Current macOS accepts the command but emits a deprecation
warning and directs callers to `diskutil eject`. A manual install also showed
that using the wrong `diskutil image detach` form leaves the volume mounted.

## Change

- `scripts/package-mac-qa.sh` now ejects its verification mount with
  `diskutil eject`.
- `scripts/release-mac.sh` uses the same command in its trapped cleanup path.
- Release tests require the new command and reject the deprecated one.
- The existing cleanup traps, mounted-state guard, and mount-directory cleanup
  remain in place.

## Direct command proof

Build 1008 was mounted read-only at a fresh private mount point, then
`diskutil eject <mount-point>` returned success and removed the mounted volume.
The empty mount directory was removable immediately afterwards.

## Clean Build 1010 proof

- Source commit: `8955e9fa0f041393d3e8d316ca1f2bd7d544e1f3`
- Artifact: `dist/qa/debrief-0.1.0-1010-arm64-local-qa.dmg`
- Size: `84,284,928` bytes
- SHA-256: `89bbca638e9468d34e88152337ed24f18f0e80321e0cac2ae1ef3f7e1dd9b3b8`
- Clean-worktree suite: `813 passed in 43.29s`
- macOS release tests before packaging: `32 passed in 1.30s`
- DMG CRC and exported SHA-256: passed
- Mounted-image and copied-install sandbox, quest, product-flow, deterministic
  model, injected `503`, and resume gates: passed
- Native crash gate: passed
- Foreground-motion idle: `2.526%` of one core, `290.328 MB` peak RSS,
  `0 MB` growth
- No Build 1010 verification mount remained after the release chain exited.

## Installed application

Build 1010 is installed at `/Applications/debrief.app`. The previous Build 1008
app is retained at:

`/tmp/debrief-build1008-backup.LsdJO3/debrief.app`

The installed app independently passed exercise sandbox, quest, and five-route
product-flow smokes. A real-state copy audit then found `9` provider families
and `11` projects in `0.122s`; source and copied databases were unchanged,
network was denied, and no crash or residual process remained.

## Remaining boundary

This is an ad-hoc local QA build. Developer ID signing, Apple notarization,
GitHub-hosted Windows/Linux proof, an SPDX license decision, and a metered
official-provider check still require external credentials or repository state.

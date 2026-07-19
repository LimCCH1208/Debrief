# Build 930 external release handoff

Date: 2026-07-19
Source commit: `96d49f5f21422cbb36fea1299f45e8300676b89b`

## Current product boundary

- Debrief opens on the Agent chooser and teaches through a generated course map, ordered quests, code evidence, practice, repair, settlement, and spaced review.
- Teaching remains proactive and beginner-readable, but the later product decision removes virtual teacher portraits, dialogue, and teacher animation from the shipped product.
- Windows, macOS, and Linux are the repository target. macOS is the current real-GUI and signed-release environment, not the product boundary.
- Build 926 is the latest complete local QA DMG. Build 929/930 harden and verify the clean-worktree release preflight without claiming a newer packaged artifact.

## Proven locally

- Full automated suite: `765 passed` at Build 929.
- Build 926 QA DMG passed image verification, three isolated launches, data preservation, exercise sandbox, quest flow, five-route product flow, deterministic live-model recovery, restart recovery, foreground power, and native-crash gates.
- Clean Build 930 release preflight passes the macOS host, native arm64, target architecture, required tools, product version, monotonic build number, Git commit, and clean-worktree checks.
- Clean Build 930 public-source audit covers 236 files and 5,698,692 bytes with zero violations, `technical_ready: true`, and `source_dirty: false`.

## External acceptance gates

### 1. Select a source license

Required input: the project owner's SPDX license decision.

- Apache-2.0 is the engineering recommendation when an explicit patent grant and contribution protection are desired.
- MIT is the simpler permissive option when minimal terms are preferred.
- This repository does not choose the legal license on the owner's behalf.

Pass condition: root `LICENSE` contains the selected standard license text; `python scripts/check_public_source.py` reports `license_present: true` and `publish_ready: true` in a clean checkout.

### 2. Create and connect the intended GitHub repository

Required input: repository owner, repository name, and public/private decision. Creating an external repository is not performed without that authorization.

Pass condition: `git remote get-url origin` resolves to the intended repository, the current branch is pushed, and the Windows, macOS, and Ubuntu jobs in `cross-platform-ci.yml` are green for the same commit. The `Public source release` workflow must produce the tarball, Git bundle, manifest, and checksums from that commit.

### 3. Provide Apple distribution credentials

Required input: an installed `Developer ID Application` certificate with private key and an authenticated `notarytool` Keychain profile.

Pass condition: the clean-worktree preflight reports `signed_release_ready: true`; `scripts/release-mac.sh` produces a Developer-ID-signed, notarized, stapled DMG that passes Gatekeeper, sandbox, product-flow, live-model, power, and native-crash gates. Ad-hoc Build 926 is not sufficient evidence.

### 4. Approve one metered provider acceptance run

Required input: a user-owned official-provider or trusted-proxy API credential and explicit approval for a metered request. Credentials must enter through the App's model page and platform credential store, never an audit file or command-line argument.

Pass condition: the packaged App discovers an allowed model, generates a project course, completes grading and one repair path, survives one injected or naturally observed transient failure, restarts with the selected route intact, and records only redacted request metadata. The deterministic local relay does not count as paid-provider evidence.

## Stop rule

No remaining gate can be completed by another local code change without inventing a legal decision, creating an unauthorized external repository, obtaining unavailable signing credentials, or spending against a user account. Do not mark the overall release complete until all four external acceptance gates have direct evidence for one source commit.

## Evidence

- `macos-release-readiness.json`
- `public-source-report.json`
- `../build_926_animation_runtime_2026-07-19/README.md`
- `../build_929_release_preflight_2026-07-19/README.md`

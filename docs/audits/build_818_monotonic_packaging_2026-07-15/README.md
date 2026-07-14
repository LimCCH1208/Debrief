# Build 818 monotonic packaging audit

Scope: prevent a Mac package from receiving a lower `CFBundleVersion` after a manually numbered delivery.

## Root cause

Build 817 had already been delivered while the repository contained 804 commits. The build, QA, CI, and signed-release paths still derived their defaults independently, so an ordinary local build could silently return to 804 and the signed GitHub workflow could restart at its own low run number.

## Fixed

- Added the committed build floor `installer/macos-build-number.txt` and set it to 818.
- Added one shared resolver used by local builds, QA packaging, CI verification, and signed releases.
- Default local and CI builds now use the larger of the committed floor and Git commit count.
- Explicit build numbers below the committed floor fail closed; compatible higher dotted values remain supported.
- The signed release workflow derives an unattended build number from the committed floor plus its monotonic workflow run number.

## Verification

- Focused release tests: `18 passed`.
- Full suite: `517 passed`.
- Default resolver without `DEBRIEF_BUILD_NUMBER`: `818`.
- Explicit regression check with `DEBRIEF_BUILD_NUMBER=817`: rejected.
- App bundle: `CFBundleVersion=818`, `CFBundleShortVersionString=0.1.0`, `arm64`.
- DMG CRC verification, read-only mount, packaged exercise sandbox, application launch smoke, and private data permissions: passed.
- Local QA DMG: `dist/qa/debrief-0.1.0-818-arm64-local-qa.dmg`.
- SHA-256: `2ee25b43545889bed04835229ecca69a5581d481b5d66b03dd91cb842eb9d840`.

## Visual evidence

- `01-code-evidence.png`: fresh deterministic render from the Build 818 source. This release changes packaging only, so the approved visual layout remains unchanged.

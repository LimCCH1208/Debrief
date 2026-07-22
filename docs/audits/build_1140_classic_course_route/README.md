# Build 1140 Classic Course Route

## Product change

- Restored the original two-column course workspace: ordered lessons on the left and the current lesson on the right.
- Removed the separate blue quest-map screen from the normal entry and completion flow.
- Kept progression state, locked lessons, checkpoints, XP, settlement feedback, model recovery, and restart resume behavior.
- Hidden legacy map controls are no longer exposed through macOS accessibility.

## Evidence

- Screenshot: `01-classic-course-route.png`
- Source commit: `53814f4`
- Installed bundle: `/Applications/debrief.app` (`CFBundleVersion=1140`)
- QA DMG: `dist/qa/debrief-0.1.0-1140-arm64-local-qa.dmg`
- SHA-256: `fab5554cc9c36419d9b21251aafc3d684bc8303e823f98c0413735596cb0b9e1`

## Verification

- Full source suite: 920 passed.
- Installed `--product-flow-smoke`: passed.
- Live model failure, retry, grading, settlement, restart, and separate-process resume: passed.
- macOS exercise sandbox: passed outside the managed command sandbox.
- Native crash gate: passed.
- QA packaging and idle-power gate: passed.

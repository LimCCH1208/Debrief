# Build 926 animation runtime audit

Date: 2026-07-19

## Scope

This pass reduces foreground animation wakeups without removing the visible motion on the Agent entry route.

- `ProjectIntakeSignal` can now share its parent's animation clock.
- `AgentDiscoveryView` advances source cells and the intake path from one 800 ms timer.
- `HomeWidget` uses an 800 ms pulse and stops when the application is in the background.
- Runtime reports name each active timer, its owner, and its interval.

## Verification

- Targeted UI and lifecycle tests: `72 passed`
- Full suite before packaging: `763 passed`
- `scripts/build-mac.sh`: `763 passed`, arm64 app build, product-flow smoke, live-model recovery and separate-process resume, native crash gate
- Frozen bundle: `dist/debrief.app`, `CFBundleVersion=926`
- QA DMG: `dist/qa/debrief-0.1.0-926-arm64-local-qa.dmg`
- QA DMG SHA-256: `d4346fa3641598a1583a970072daa8bbc1e00d27a2b1af0b9fda036db7d2d973`
- Mounted and isolated-install QA: image checksum, exercise sandbox, quest flow, five-route product flow, live-model recovery, separate-process resume, three launches with database preservation, idle-power gate, and native-crash gate passed

The runtime budget deliberately forces foreground motion even though the offscreen QA process reports `ApplicationInactive`. This prevents a background pause from producing an artificially low result.

| Sample | Active timers | CPU, one core | Peak RSS | RSS growth |
|---|---:|---:|---:|---:|
| Build 924 baseline | 3 | 4.381% | 284.578 MB | 0 MB |
| Source Build 926 | 2 | 0.802% | 189.453 MB | 0.016 MB |
| Frozen Build 926, run 1 | 2 | 0.059% | 285.938 MB | 0.016 MB |
| Frozen Build 926, run 2 | 2 | 0.037% | 299.359 MB | 0 MB |
| Installed QA DMG Build 926 | 2 | 0.061% | 280.516 MB | 0.016 MB |

Both frozen runs report the same active owners:

- `AgentDiscoveryAmbientTimer`, `AgentDiscoveryView`, 800 ms
- `HomeLearningSignalTimer`, `HomeWidget`, 800 ms

## Artifacts

- `source-runtime.json`
- `idle-power-run-1.json`
- `idle-power-run-2.json`
- `qa-dmg-manifest.json`
- `qa-dmg-idle-power.json`
- `qa-dmg-native-crash-gate.json`
- `agent-entry-shared-clock.png`

The screenshot is a current render of the Agent chooser route whose ambient motion is covered by this audit. Static composition is intentionally unchanged.

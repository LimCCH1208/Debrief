# Build 889 first-use product flow gate

## Result

The packaged product smoke now follows the first-use path inside real
`MainWindow` instances instead of testing the Agent page as an isolated widget
and then injecting project state into a separate window.

The gate proves that:

- a fresh launch starts on Agent project memory with project routes disabled;
- an empty Gemini CLI source truthfully reports the scanned data types and
  `0 projects / 0 import routes`;
- selecting a project-only route without a project stays on the Agent page and
  explains the next action;
- the accessible `Start current project course` button on a Codex project emits
  through `AgentDiscoveryView`, `ImportController`, local index restoration,
  and the course map;
- the existing model picker, five main pages, evidence round trip, and code
  replay recovery remain in the same frozen-App smoke.

This same smoke runs during the local macOS build, the QA DMG gate, the signed
release script, and the macOS CI workflow.

## Verification

- Focused first-use and macOS release tests: `83 passed`.
- Full repository suite: `637 passed`.
- Build `889`, native `arm64`, strict ad-hoc signature verification passed.
- The mounted QA DMG and `/Applications/debrief.app` passed exercise sandbox,
  quest flow, first-use product flow, live-model retry/recovery, and isolated
  startup checks.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker`.
- QA DMG SHA-256:
  `c3eb5f718b1808b9165b67e00e0758726b0d7984b9eadd00580cc95c0218f446`.

## Evidence

- `rendered/00-agent-entry.png` records the preserved teacherless Agent entry.
- The QA manifest and checksum bind the evidence to Build 889.
- `qa-native-crash-gate.json` and `installed-native-crash-gate.json` cover the
  mounted/installed release paths.

The Mac was locked during the physical mouse attempt, so this round does not
claim a new manual GUI walkthrough. The frozen Qt signal path and installed App
gates are complete; Developer ID signing, Apple notarization, hosted CI, and a
paid-provider request remain external release requirements.

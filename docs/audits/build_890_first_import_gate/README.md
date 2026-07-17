# Build 890 first project import gate

## Result

The frozen-App product smoke no longer starts with a project and concept row
prewritten into SQLite. It now exercises the first import path that previously
carried the highest native-thread crash risk:

1. A Codex project exists only in the Agent entry and is absent from debrief's
   database.
2. The accessible course button starts the real `ImportWorker`.
3. The worker scans the source file, extracts `async def build_route`, publishes
   the project snapshot atomically, emits native `finished`, and releases both
   the window and controller thread references.
4. The completed import opens the local course map and enables all project
   routes.
5. Returning to the Agent entry and selecting the same project again reuses the
   local index without starting another scan.

The gate still continues through model setup, all five main pages, evidence
round-trip, and code replay model recovery. It runs in local builds, QA DMG
packaging, signed release packaging, and macOS CI.

## Verification

- Focused import, shell, product, and macOS release tests: `72 passed`.
- Full repository suite: `637 passed`.
- Build `890`, native `arm64`, strict ad-hoc signature verification passed.
- The mounted QA DMG and `/Applications/debrief.app` passed exercise sandbox,
  quest flow, first-import product flow, live-model retry/recovery, and isolated
  startup checks.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker`.
- QA DMG SHA-256:
  `d8336dfd28df76477fa870d6deae75986e923be35f0fc1e7988f7136cca909eb`.

## Evidence

- `rendered/12-project-transition.png` records the existing project-import
  transition surface. This round changes its runtime proof, not its UI design.
- The QA manifest and checksum bind the evidence to Build 890.
- `qa-native-crash-gate.json` and `installed-native-crash-gate.json` cover the
  mounted and final installed paths.

Developer ID signing, Apple notarization, hosted CI, and a paid-provider request
remain external release requirements.

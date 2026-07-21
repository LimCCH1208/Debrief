# Build 1123 grading deduplication audit

## Scope

Build 1123 closes the Qt scheduling window where the same saved answer could
start two grading workers before `QThread.isRunning()` became true. A queued
grade now counts as active, duplicate submissions cannot overwrite the answer
being graded, and the pending marker is released after either success or error.

Source commit: `bbccee2` (`Deduplicate queued grading requests`).

## Verification

- Focused curriculum and model-picker tests: 96 passed.
- Full source and clean package suites: 906 passed.
- A dedicated regression holds the first answer while a worker is scheduled,
  blocks a second submission, then permits a new grade after the first request
  settles.
- The frozen app completed the real model recovery path through the model
  picker, awarded 55 XP, entered the next quest, and restored the same progress
  in both same-process and separate-process restarts.
- The deterministic relay recorded 25 HTTP events: 14 successful responses and
  9 deliberately injected 503 responses across the retry paths.
- Keychain cross-build identity, exercise sandbox, quest flow, product flow,
  installed data preservation, idle power, and native crash gates passed.
- Foreground motion idle measured 2.42% of one CPU core with 0.047 MB RSS
  growth. No new crash reports appeared for `debrief` or
  `debrief-exercise-worker`.

## Visible evidence

- `screenshots/02b-model-key-recovery.png`: the saved answer waits at the exact
  lesson and exposes the real model-selection action.
- `screenshots/04-settlement.png`: the recovered grade reaches evidence-backed
  lesson settlement and displays the persisted XP reward.
- `screenshots/08-process-restarted-course-map.png`: a new app process restores
  the completed route and progress.
- `journey.json`: machine-readable recovery and restart assertions.
- `requests.jsonl`: model discovery, streamed grading, retry, and repair calls.

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1123-arm64-local-qa.dmg`
- SHA-256: `ca2ac6ce1ba9547902143b6367144bffbdb20bcb226fa192a54e2a3dad511c7e`

This round changes grading scheduling only. It does not alter the retained
Agent-selection home page, lesson content, or virtual-teacher decision.

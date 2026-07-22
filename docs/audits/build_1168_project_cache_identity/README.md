# Build 1168 project cache identity audit

## Scope

This round fixes a data binding defect without changing the accepted graphite UI:

- Curriculum caches are bound to the normalized project path, not only a reusable numeric project ID.
- Read-only project previews ignore mismatched caches without mutating user data.
- Course loading prefers a matching backup; if neither active cache belongs to the project, both files are preserved under `curriculum/orphaned/` before regeneration.
- Native macOS paths and Windows drive/UNC paths use platform-appropriate identity normalization.

The saturated blue gameful course map is not part of Build 1168. The installed course route retains the classic graphite, warm-white, gray-green, and restrained amber palette shown in `screenshots/01-course-map.png`.

## Verification

- Full source suite: `947 passed`.
- Frozen package gate: `curriculum cache recovery and project identity smoke passed`.
- Installed product flow: passed.
- Installed live-model flow, recovery, restart, and replay journey: passed.
- Native crash gate: passed; no new `debrief` or exercise-worker crash reports.
- Foreground idle gate: passed at 2.602% of one CPU core with 0.016 MB RSS growth.
- Real-state compatibility: 9 providers and 14 projects discovered; source and copied databases remained unchanged; network was denied by the seatbelt profile; no residual processes remained.
- The nine files in the real user curriculum directory retained the same path/hash set before and after the full test, package, install, and compatibility run.

## Artifacts

- `journey.json` and `requests.jsonl`: deterministic live-model journey evidence.
- `screenshots/`: course map, recovery, repair, settlement, replay, restart, and next-lesson states.
- `real-state/report.json`: real user-state compatibility report.
- `debrief-0.1.0-1168-arm64-local-qa.dmg.*`: checksum, manifest, idle-power, and native-crash evidence.

The signed local QA DMG itself remains in `dist/qa/` and is intentionally not committed.

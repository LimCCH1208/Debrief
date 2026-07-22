# Build 1161 local route persistence audit

## Scope

- Persist the complete local fallback course map before it becomes visible, so restart and rescan cannot silently remap learner progress to different lesson content.
- Preserve the existing model-generated route upgrade path; this change does not add another course mode or another control.
- Keep the accepted graphite course layout. The retired blue `PROJECT ROUTE`, `NEXT MISSION`, and `DAILY SIGNAL` composition is not part of this build.
- Treat color as a local state accent on endpoints, focus, and completion feedback, not as a full-page course theme.

## Product behavior

- First import with no model credentials creates and atomically stores a usable local course route.
- Returning to the Agent view exposes `开始第 1 关` instead of asking the user to generate the same route again.
- Restarting after the project index changes restores the same route IDs and lesson titles from cache.
- Selecting or replacing a review model can still regenerate richer lesson content through the existing path.

## Verification

- Git commit: `1dbcc12`
- Installed app: `/Applications/debrief.app`
- Installed build: `1161`
- Focused curriculum/cache/language tests: `88 passed`
- Product-flow tests: `79 passed`
- Full test suite: `936 passed`
- Packaged product-flow smoke: passed
- Installed live-model recovery and separate-process flow: passed
- Exercise sandbox and curriculum cache recovery: passed
- Native crash gate: passed; no new `debrief` or `debrief-exercise-worker` reports
- Foreground motion idle: `3.067%` of one core; RSS growth `0.0 MB`
- DMG SHA-256: `51b03973e40b1af8f25eec1327f6c8d3d752340ab4c344615b53d50a8478dc75`

## Visual evidence

- `screenshots/01-course-map.png`: restrained black/graphite split course view remains the primary learning route.
- `screenshots/09-process-restarted-next-quest.png`: next-quest feedback uses neutral graphite, fine lines, and a muted warm state accent instead of a blue field.
- `screenshots/10-process-restarted-next-lesson.png`: process restart returns to the same course layout and preserved route.

# Build 1344 full learning and credential validation

- Installed app: `/Applications/debrief.app`
- Real project: `/Users/a1-6/Documents/debrief`
- Source files indexed: 528
- Concepts indexed: 1860
- Generated lessons: 5

## Result

Build 1344 completed the isolated real-project journey twice. The second run
used the native macOS credential store and verified that the QA model credential
survived both an in-process restart and a completely separate app process.
The QA credential was removed when the run finished.

The journey completed all five lessons, two project-runtime attempts, course
settlement, project switching, progress restoration, spaced review, course
refresh, and a second process restart. The final course total was 255 XP and the
post-review total was 265 XP.

The installed app's real user data was not modified. Its current "API Key needs
revalidation" screen is an old credential-slot migration state; the first lesson
body has not yet been generated, so the connection requirement is accurate.

## Evidence

- `journey.json`: UI journey assertions and persisted learning state
- `backend-journey.json`: database and backend integrity checks
- `01c-teaching-first.png`: generated teaching content
- `02d-model-key-revalidated.png`: credential recovery
- `04-settlement.png`: first lesson settlement
- `13-course-complete-celebration.png`: full course completion
- `18-process-restarted-reviewed-course.png`: reviewed course after process restart

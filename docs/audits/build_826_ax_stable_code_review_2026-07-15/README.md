# Build 826 macOS accessibility crash audit

## Reproduction and diagnosis

Packaged Build 825 crashed while macOS requested the complete accessibility
hierarchy on the Code Evidence route. The real report is
`debrief-2026-07-15-081122.ips` and records:

- app version `0.1.0 (825)`;
- `EXC_BAD_ACCESS` / `SIGSEGV` on the main thread;
- the fault inside `NSAccessibilityAttributeAccessorInfo` while copying the
  hierarchy;
- a live `QFileInfoGatherer` thread from Qt's `QFileSystemModel`.

The failing surface exposed a filesystem tree whose rows could change in the
background while AppKit enumerated the same native accessibility objects.

## Fix

- Replaced `QFileSystemModel` and its proxy with a synchronous, lazy
  `QStandardItemModel`.
- The root directory loads one level only; child directories load when the
  learner expands them.
- Ignored and symlinked directories remain pruned.
- Stable path and accessibility metadata are stored directly on each item.
- Retired models stay alive while macOS releases cached accessibility indexes.
- Explicit re-import clears the old code tree before binding the newly scanned
  project, including re-imports of the same path.

## Packaged end-to-end acceptance

The Build 826 app ran against an isolated copy of the user's real
`screen-assistant` database and a loopback-only OpenAI-compatible QA relay.
Project code remained on its original read-only path and no prompt left the
machine.

1. A complete accessibility read returned all 23 course lessons.
2. A second consecutive read completed with the app still alive.
3. Code Evidence opened `run_test_loop.py`; project-tree binding took `0.007s`.
4. The app issued a real streaming `POST /v1/chat/completions` using model
   `debrief-qa-teacher` and persisted the resulting review locally.
5. Navigation returned to the 23-lesson course map.
6. A second course accessibility read reported no hierarchy change and the app
   remained alive.
7. No Build 826 `debrief` crash report was created. The latest report remains
   the reproduced Build 825 failure at `08:11`.

## Visual evidence

![Stable code evidence route](01-code-evidence.jpeg)

![Streaming model review](02-model-review.jpeg)

![Returned course map](03-returned-course.jpeg)

## Verification

- Stable-tree and re-import regression set: 42 passed.
- Full suite: 525 passed.
- `scripts/package-mac-qa.sh`: passed.
- arm64 build, DMG CRC, mounted launch and installed replacement: passed.
- Exercise Seatbelt smoke: passed.
- Installed launches: 2; app data and database preserved.
- App version: `0.1.0 (826)`.
- DMG: `debrief-0.1.0-826-arm64-local-qa.dmg`.
- SHA-256: `50a6b583f91e0c86bd6c000cee3d29ec4ab5681eba1c95ed09872392bc56c2cd`.

## Remaining boundary

This closes the reproduced macOS accessibility crash for the current Code
Evidence implementation. Public distribution still requires Developer ID
signing and Apple notarization. A paid-provider request remains credential
gated; the loopback relay validates the same HTTP, SSE, worker, queue and
persistence path without spending credits or transmitting project code.

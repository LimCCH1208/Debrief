# Build 825 course-first startup audit

## Problem reproduced

A Build 824 launch with the live user profile logged model-router startup at
`01:55:00.083`, but did not reach `show_curriculum` until `02:41:14.775`.
That interval made the app indistinguishable from a crash even though the
process remained alive.

The startup restore path was doing code-evidence work before showing the
course:

- `CodePanel.set_project()` created a `QFileSystemModel` for the entire project.
- `first_python_file()` used `Path.rglob()`. Its ignored-directory check ran
  only after traversal, so `.git`, `node_modules`, virtual environments, build
  outputs, and linked directories were still walked.

## Fix

- Project traversal now uses top-down `os.walk()` and removes ignored or
  symlinked directories before descent.
- Course restore and completed project import no longer initialize the code
  evidence tree.
- The code tree is bound only when the learner opens Code Evidence or follows a
  code reference from a lesson.
- Course-reference and lesson-chat routes use the same lazy binding gate, so
  the optimization does not break downstream navigation.

## Real-profile timing

The user's real config and database were copied into an isolated directory.
The project files themselves remained read-only at their real paths.

Source runtime with the real database copy:

```text
construct=0.303s
project=/Users/a1-6/Documents/AI-Migration-Projects/screen-assistant
code_root=None
route=curriculum

evidence_bind=0.012s
code_root=/Users/a1-6/Documents/AI-Migration-Projects/screen-assistant
file=run_test_loop.py
route=split
```

Packaged Build 825 logs:

```text
07:48:37.526 debrief startup
07:48:37.902 show_curriculum project_id=10
07:48:39.090 agent discovery complete: 9 sources / 8 projects
```

The packaged app therefore restored the course in `0.376s`. A fresh macOS
accessibility read returned the complete course window in `1.91s`. One earlier
Computer Use request remained queued for several hours even though the app log
showed a sub-second restore; that tool-side delay is excluded from product
startup timing rather than being misreported as a debrief hang.

## Visual evidence

The frame below was rendered from the current Build 825 source with the same
isolated real database copy. It confirms course-first restoration while the
code evidence tree remains unloaded.

![Course-first recovery](course-first-recovery.png)

## Verification

- Scanner and code-panel tests: 11 passed.
- Startup/import/curriculum regression set: 70 passed.
- Full suite: 523 passed.
- `scripts/package-mac-qa.sh`: passed.
- DMG checksum and CRC: passed.
- Exercise Seatbelt smoke: passed.
- Installed launches: 2; user data and database preserved.
- App version: `0.1.0 (825)`.
- DMG: `debrief-0.1.0-825-arm64-local-qa.dmg`.
- SHA-256: `91ebd796bbd2e7523dcfe1cf885828f5a0430b2eb33a74dec5c14b351a5a1642`.

## Remaining boundary

Formal distribution still requires Developer ID signing and Apple
notarization. Real paid-provider latency remains a credential-gated acceptance
item and is separate from local startup restoration.

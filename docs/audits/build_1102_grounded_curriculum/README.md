# Build 1102 Grounded Curriculum Audit

## Problem

The active first lesson was derived from `main.py:14`, but its cached teaching detail had no `## 4` project-evidence section and no detail-level code reference. The learner had already submitted an answer, so deleting the lesson cache would have lost real progress.

## Installed-app result

- Installed application: `/Applications/debrief.app`
- Build: `1102`
- Active lesson: `程序从哪里开始运行`
- Preserved state: the submitted first-checkpoint answer remains unchanged and the lesson still resumes at `当前关卡等待模型`.
- Detail cache migrated from version 9 to 10.
- Verified evidence `main.py:14` was added from the scanner-owned lesson skeleton.
- Missing `## 4. 把这条判断带回你的项目` was inserted without asking the model to invent a path or line.
- A model response that omits its evidence field is repaired from verified scanner data; an explicit model-invented reference still fails the quality gate.

The pre-migration course file is preserved at `/private/tmp/curriculum_9-before-build1102.json` for local rollback inspection.

## Verification

- Targeted curriculum, cache, prompt, and live-model tests: 42 passed.
- Full test suite: 890 passed.
- Frozen live-model flow passed model discovery, SSE, injected 503 recovery, repaired lesson prefetch, grading, adaptive repair, and separate-process resume.
- Product flow, exercise sandbox, quest flow, DMG verification, and two-process native crash gate passed.
- Foreground motion idle power: 2.618% of one CPU core; RSS peak 280.594 MB; growth 0 MB.
- DMG: `dist/qa/debrief-0.1.0-1102-arm64-local-qa.dmg`
- SHA-256: `ff101925e4aec691e8b233db8db862f18bf915d696a0bf73dda607e965533424`

## Evidence

- `installed-course-recovery.jpeg`: installed Build 1102 resumes the saved checkpoint and exposes the model recovery action without resetting the route.

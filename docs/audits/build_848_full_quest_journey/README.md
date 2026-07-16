# Build 848 Full Quest Journey

Date: 2026-07-16

## Product Boundary

- The Agent chooser remains the startup homepage.
- Selecting an indexed Agent project opens or restores its course map.
- Mira and Rowan are not part of the shipped teaching experience.
- Teaching remains in the lesson, project evidence, practice, repair, settlement,
  XP, and unlock flow.

## Fixes In This Build

- Replaced the variable-specific `describe_state` prompt with a generic prompt
  that asks for the learner's reasoning and result.
- Updated the exercise type and title to `简述判断` and `说明状态与依据`.
- Extended the deterministic OpenAI-compatible QA relay to cover grading and
  same-type repair generation, with the same semantic quality gate used in the
  production curriculum controller.

## Packaged Mac Walkthrough

The final Build 848 app was copied to an isolated QA bundle and launched through
macOS LaunchServices with a fresh data directory and a loopback-only compatible
model relay. No user configuration, database, or paid provider request was used.

Observed journey:

1. Launch opened on the Agent chooser.
2. Codex -> `debrief` imported 170 files and generated a five-lesson map.
3. The first free-text answer passed and awarded 10 XP.
4. The second answer was deliberately wrong and awarded no XP.
5. The backend generated a different MCQ repair exercise.
6. The repair answer passed and awarded 15 XP.
7. Archiving the lesson awarded 30 XP and unlocked lesson two.
8. After closing and relaunching the app, the Agent chooser remained the
   homepage, 55 XP remained, lesson one was archived, and lesson two was
   available.

SQLite evidence:

```text
exercise_correct   lesson_01#0  correct    10 XP
exercise_wrong     lesson_01#1  wrong       0 XP
exercise_repaired  lesson_01#2  correct    15 XP
lesson_completed   lesson_01    completed  30 XP
```

Persisted node states were `archived`, `available`, `locked-risk`,
`locked-risk`, `locked-risk`. The quest run ended at `lesson_complete` with one
recorded mistake. The loopback relay received nine real streaming completion
requests covering the course, prefetch, grading, and repair path.

## Screenshots

- `01-agent-home.png`: preserved Agent chooser startup.
- `03-lesson-generic-prompt.png`: corrected free-text exercise guidance.
- `04-wrong-answer-repair.png`: generated same-type repair checkpoint.
- `06-settlement-overlay.png`: explicit learner-controlled completion beat.
- `07-next-lesson-unlocked.png`: first lesson archived and second unlocked.
- `08-restart-agent-home-xp.png`: restart returns to Agent chooser with 55 XP.
- `09-restart-progress-restored.png`: persisted route after reselecting the project.

## Verification

- `555 passed`
- exercise sandbox smoke passed
- quest flow smoke passed
- DMG CRC verification passed
- copied-install and second-launch smoke passed
- ad-hoc code signature verification passed for the isolated walkthrough bundle

Artifact:

```text
dist/qa/debrief-0.1.0-848-arm64-local-qa.dmg
SHA-256 c1fd8d964f86f1c3cc32770e57beb7f19cdc461a7d138cd433c2bd7548f2a11b
```

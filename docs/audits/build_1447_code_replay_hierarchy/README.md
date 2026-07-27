# Build 1447 Code Replay Hierarchy

Build 1447 narrows the default code replay view to the two things needed for the
current task: the source and its replay explanation.

## Product change

- The project file index is collapsed after the first source file opens.
- `索引` expands or collapses the complete file tree without removing navigation.
- Narrow code panes hide secondary route and symbol metrics while retaining the
  file name, line count, and focused line.
- Replay, practice, concept, course-return, and global navigation remain mounted.

## Verification

- Source test suite: `1232 passed`.
- Clean build test suite: `1232 passed`.
- Clean QA artifact commit: `531facf2057fc0e055746b1685c86f3263a0a86e`.
- Installed app: `/Applications/debrief.app`, Build `1447`.
- DMG: `dist/qa/debrief-0.1.0-1447-arm64-local-qa.dmg`.
- Package gates passed: signature, Keychain, sandbox, quest flow, curriculum
  recovery, model interruption recovery, idle power, and native crash scan.
- Installed real-project journey passed against this repository: 566 source
  files, 1845 concepts, five evidence-backed lessons, two runtime attempts, five
  completed lessons, 255 course XP, and 265 XP after spaced review.
- Same-process restart, separate-process restart, project switching, original
  progress restoration, replay trail, and course-refresh preservation passed.

## Visual evidence

- `installed-code-replay-recovered.png`: installed Build 1447 after a recovered
  model response on `main.py:8`.
- `main-workbench-1280.png`: compact full-window source rendering.
- `main-workbench-default.png`: 1400 x 900 source rendering.
- `code-replay-default.png`: code-first default state.
- `code-replay-index-open.png`: complete file index restored on demand.

`installed-journey.json` and `installed-backend-journey.json` contain the
machine-readable acceptance results.

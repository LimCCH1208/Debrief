# Build 1099 Course Concept Continuity Audit

## Acceptance target

Keep the active course lesson connected across Course Route, Concept Ledger, and Code Evidence. Opening the concept ledger must not select an unrelated alphabetic code symbol.

## Installed-app result

- Application: `/Applications/debrief.app`
- Build: `1099`
- Project: `debrief`
- Active lesson: `程序从哪里开始运行`
- Active concept: `entry_point`
- Bound evidence: `main.py:14`
- Concept Ledger opened with `entry_point` selected.
- `开始概念练习` navigated to Code Evidence and selected line 14.

## Evidence

- `active-lesson-concept.jpeg`: Concept Ledger focused on the active lesson concept.
- `concept-evidence-return.jpeg`: Code Evidence opened at `main.py:14`.

## Verification

- Targeted tests: 58 passed.
- Full test suite: 887 passed.
- macOS QA package gates passed, including live-model recovery, separate-process resume, exercise sandbox, quest flow, native crash, and foreground-motion idle-power checks.
- DMG: `dist/qa/debrief-0.1.0-1099-arm64-local-qa.dmg`
- SHA-256: `a276fbdf2968e012cb2d8b2a9638a3cd5bb1f023f113cc68e3d40dd8eb7aa1a8`
- Idle power: 2.309% of one CPU core; RSS 277.969 MB with 0 MB growth.

# Build 918 verified-transfer receipt

## Scope

Build 918 binds lesson completion, next-quest unlock, and the visible mastery
receipt to the same checkpoint state. A role-aware lesson with multiple root
checks cannot be archived without a verified `transfer` checkpoint. A correct
repair linked to that transfer checkpoint counts as recovery, while an
unrelated correct answer does not.

The settlement beat now shows three concise facts: the project code location,
the verified transfer scenario, and the next route. The body keeps the result
brief; the specific scenario appears once in the `TRANSFER` receipt. Legacy
role-less exercises retain their historical completion behavior and are shown
as a general mastery receipt rather than being mislabeled as transfer proof.

## Visual evidence

- `07-mastery-receipt.png`: wide verified-transfer receipt.
- `07b-mastery-receipt-narrow.png`: 860 x 720 receipt with responsive body
  height and middle-elided code evidence.
- `08-real-mac-build-918.png`: installed `/Applications/debrief.app` on the
  real Agent chooser.
- `09-real-mac-course-map.png`: the real debrief project on the course-first
  quest map.
- `10-real-mac-understanding-check.png`: the installed app inside the first
  understanding checkpoint.
- `02-daily-signal-complete.gif`, `04-route-unlock.gif`,
  `05-mission-entry.gif`, and `06-chain-feedback.gif`: event-driven quest
  motion retained from the existing design system.

## Verification

- `PYTHONPATH=. .venv/bin/python -m pytest -q`: 696 passed.
- Transfer gate tests cover missing transfer, direct success, linked repair,
  and unrelated answers.
- Local OpenAI-compatible relay: course generation, grading, retry, injected
  outage recovery, and UI flow passed without using a paid provider.
- Product-flow, exercise-sandbox, quest-flow, DMG mount, overwrite install,
  relaunch, data preservation, and deep ad-hoc signature checks passed.
- Foreground-motion idle gate: 0.333% of one CPU core, 289.203 MB peak RSS,
  and 0 MB RSS growth.
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed bundle: `0.1.0 (918)`.
- DMG: `dist/qa/debrief-0.1.0-918-arm64-local-qa.dmg`.
- SHA-256: `e3a8af38979013eac734ed9e9429bf1902e8f9ebbec1fcead9c2489323583181`.


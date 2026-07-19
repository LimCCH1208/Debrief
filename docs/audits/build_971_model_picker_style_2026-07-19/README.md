# Build 971 Model Picker Style Acceptance

Build 971 fixes the model selection page stylesheet parse warning found during
the whole-product palette render. The visible palette remains the restrained
Build 968 direction; this round does not introduce another saturated accent.

## Fix

`ModelPickerDialog` emitted `Could not parse stylesheet of object QListWidget`
because one non-formatted QSS fragment closed the widget rule with `}}`. The
fragment now uses a single closing brace. A Qt message-handler regression test
constructs and shows the dialog, then fails if Qt emits the parse warning.

`model-picker-source-render.png` is a 980 x 720 offscreen source render after
the fix. It is visual regression evidence, not a claim of installed GUI input.
The complete scene renderer finished without another stylesheet parse warning.

## Verification

- Targeted model picker tests: `13 passed`.
- Full source suite: `783 passed`.
- Frozen product, quest, exercise sandbox, local model, injected 503 recovery,
  and cross-process resume smokes: passed.
- DMG checksum, mounted-image, data-preservation, and database-preservation
  checks: passed.
- Foreground-motion idle CPU: `4.221%` of one core; RSS growth: `0 MB`.
- Package crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed app: `CFBundleVersion=971`, arm64, valid ad-hoc QA signature.
- Installed startup against the real user data directory reached Agent
  discovery with 9 sources and 11 projects and remained alive. No new native
  crash report appeared during the startup window.
- DMG SHA-256:
  `e44dcdae9a53d70af43f13250d4de57939318e7c4210cf72dbcd22d712b63418`.

The Mac was locked during final installation, so this round records installed
process startup rather than a fresh installed-GUI click walkthrough. Build 968
is retained at `/Applications/debrief.app.build968-backup-20260719-234220`.

# Build 974 Lesson Evidence Readability Acceptance

Build 974 fixes a narrow-window teaching break in the lesson page. The project
evidence row previously elided the source path and clipped the explanation of
why that evidence mattered. Beginners could only recover the complete context
through a tooltip.

## Fix

`_CodeRefBar` now gives the evidence explanation its own line below the source
reference. The path, line node, and teaching explanation remain visible at the
860 px narrow-scene width without adding another panel or decorative control.
The row keeps the same restrained visual hierarchy used by the wider lesson
scene.

- `lesson-wide.png`: 1120 x 820 source render.
- `lesson-narrow.png`: 860 x 720 source render.

These images are source-render visual evidence. They are not presented as an
installed-GUI click walkthrough.

## Verification

- Targeted lesson-page suite: `56 passed`.
- Full source suite: `784 passed`.
- Frozen product, quest, exercise sandbox, local model, injected 503 recovery,
  and cross-process resume smokes: passed.
- DMG checksum, mounted-image, data-preservation, and database-preservation
  checks: passed.
- Foreground-motion idle CPU: `3.919%` of one core; RSS growth: `0 MB`.
- Package crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed app: `CFBundleVersion=974`, arm64, valid ad-hoc QA signature.
- Installed startup against the real user data directory reached Agent
  discovery with 9 sources and 11 projects in 0.148 seconds and remained alive.
  No new native crash report appeared during the startup window.
- DMG SHA-256:
  `ecced16f7e5a3d0406017837d358ec88fe2f3335b7fa5a788a89fd6e88dc2f9c`.

The Mac was locked during final installation, so this round records installed
process startup rather than a fresh installed-GUI click walkthrough. Build 971
is retained at `/Applications/debrief.app.build971-backup-20260720-000830`.

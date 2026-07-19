# Build 979 Visual QA Capture Integrity

This round fixes the deterministic UI renderer used for debrief visual review.
It does not change product colors or layout.

## Problem

The renderer wrote the curriculum onboarding marker under the Windows-style
`APPDATA/debrief` path even when the product was reading its state from the
native macOS data directory or `DEBRIEF_DATA_DIR`. Course-map captures could
therefore be covered by an onboarding overlay.

The renderer also hid quest beats with `hide()`. That bypassed the production
`dismiss()` lifecycle, so the curriculum body remained hidden and the narrow
course-map capture contained only the background.

## Fix and evidence

- The renderer now writes `onboarding_seen.json` through `user_data_dir()`.
- Quest beats are dismissed through the same lifecycle as the real Continue
  button, restoring the curriculum body before the next capture.
- Every capture now samples its visible luminance range and fails when the
  result is effectively a blank dark field; PNG write failures also stop the
  audit instead of being ignored.
- `01-curriculum-segments.png` proves the wide course route is unobstructed.
- `01b-curriculum-narrow.png` proves the same route remains visible at
  `1040 x 760` after opening a lesson and returning to the map.
- Targeted renderer tests: `4 passed`.
- Full renderer: 99 nonblank scenes passed.
- Full source suite: `790 passed`.

These are deterministic source-render screenshots, not a substitute for the
pending installed-app walkthrough while macOS is locked.

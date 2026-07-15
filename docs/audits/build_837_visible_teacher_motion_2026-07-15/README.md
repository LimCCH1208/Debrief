# Build 837 visible teacher motion

## Acceptance target

- Entering the course route must immediately show a readable one-shot teacher action.
- The resting teacher must retain a visible but restrained breathing/sway loop.
- Teacher portraits must remain transparent cutouts without a surrounding card or frame.
- Motion must continue to use the course view's shared 132 ms clock and stop while hidden.

## Evidence

- `teacher-mira-motion.gif`: Mira event action followed by the resting loop.
- `teacher-rowan-motion.gif`: Rowan event action followed by the resting loop.
- `teacher-mira-motion-mid.png`: Mira event midpoint.
- `teacher-rowan-motion-mid.png`: Rowan event midpoint.
- `01-real-window-entry.png`: packaged Build 837 immediately after opening the course route.
- `02-real-window-idle-a.png` and `03-real-window-idle-b.png`: packaged resting frames captured 1.9 seconds apart.

The two real resting frames changed 5,911 pixels inside the 120 x 115 teacher region. The portrait is now 90 x 112 px, with up to 2.2 px sway, 2.4 px breathing lift, 2.6% breathing scale, and 0.65 degree rotation. Course entry also starts the existing 1.8 second event animation.

## Verification

- `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_curriculum_view.py tests/test_teacher_celebration.py tests/test_main_window_shell.py -q` -> 56 passed.
- `scripts/package-mac-qa.sh` -> 540 passed, arm64 app/DMG built, DMG verified, exercise sandbox smoke passed.
- Packaged app: `dist/debrief.app`, version `0.1.0 (837)`.
- Local QA DMG: `dist/qa/debrief-0.1.0-837-arm64-local-qa.dmg`.

## Remaining observation

macOS still emits the pre-existing AppKit `Invalid view geometry` diagnostics shortly after startup. The app remained alive throughout this motion walkthrough; the geometry warning is tracked separately from this animation change.

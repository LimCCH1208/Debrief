# Build 835 visible teacher motion

Date: 2026-07-15

## Defect

The course teacher only moved during a 1080 ms event pulse. The portrait was
60 x 74 px and the peak displacement was easy to miss on a Retina display, so
normal use appeared static.

## Change

- The existing visible-only 132 ms curriculum clock now also drives a slow
  portrait breathing/parallax phase. No additional timer was added.
- Answer, repair, and completion events use a more legible 1800 ms pose with
  distinct direction, lift, scale, and settling motion.
- The transparent portrait is 76 x 94 px and keeps no rectangular frame or
  colored backing plate.
- A short accent sweep appears only during event feedback.
- Reduced-motion mode remains fully static.

## Verification

- `539 passed` in the package build test run.
- Build `0.1.0 (835)` passed app build, ad-hoc signature verification, DMG
  mount, exercise-worker smoke, installed-copy launch, reinstall, and persisted
  data checks.
- Both GIFs contain 46 frames at 1200 x 96, and their rest/action frames differ.
- DMG SHA-256:
  `f45de93396e1b9d1bc2536fbbdec0dac9f8f60d2ed4c60e6bba3d555dc591af4`.

## Visual artifacts

- `teacher-mira-motion.gif`
- `teacher-mira-motion-mid.png`
- `teacher-rowan-motion.gif`
- `teacher-rowan-motion-mid.png`

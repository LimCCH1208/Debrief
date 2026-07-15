# Build 833 teacher celebration audit

## Reported defects

- The prior QA capture forced `DEBRIEF_REDUCE_MOTION=1`, so it only showed the static fallback.
- The selected teacher portraits contained opaque black backdrops and visible frame pixels.
- The original entrance finished too quickly to read as an intentional animation.

## Changes

- Added deterministic Alpha cutouts for Mira and Rowan without changing their selected faces, clothing, or pose.
- Replaced the portrait card treatment with a background-free full-field composition.
- Changed the celebration to a 3.1 second, one-shot sequence: field reveal, teacher lift and rebound, then a restrained light sweep.
- Kept the reduced-motion path as the same final frame with no animation.

## Evidence

- `teacher-celebration-motion.gif`: complete motion sequence.
- `teacher-celebration-frames.jpg`: sampled animation stages.
- `teacher-celebration-final.png`: settled final frame.
- `build-833-restart-250xp.jpeg`: packaged app restart with all five lessons archived and 250 XP preserved.
- Targeted teacher tests: 9 passed.
- Full package suite: 532 passed.
- Offscreen 1400 x 900 paint and grab benchmark: 5.00 ms/frame average across 60 frames.
- Packaged assets include both `mira-cutout.png` and `rowan-cutout.png`.
- Restart acceptance found no application error, traceback, QThread failure, or relay process left running.

## Package

- DMG: `dist/qa/debrief-0.1.0-833-arm64-local-qa.dmg`
- SHA-256: `c35527e7b43b731fa6e97ab9a89d3a3d96f34d9210e6181c34a276a4e24fc72f`
- Signing: ad-hoc; not notarized.

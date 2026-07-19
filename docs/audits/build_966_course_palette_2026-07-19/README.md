# Build 966 Course Palette Acceptance

The course route now uses a local mist-silver accent instead of the global
bright blue. The accent is limited to current progress, active route ports,
hover feedback, and the learning signal; large surfaces stay graphite-black
with muted green and brass chapter tones.

## Evidence

- `course-route-muted-accent.png`: 1400 x 920 offscreen render of the active
  course map.
- Relevant tests: `75 passed` across curriculum, gameful-learning, and theme
  accessibility coverage.
- Reduced-motion rendering was used for a stable visual comparison.

## Acceptance

- No saturated blue action button or blue-purple chapter field remains.
- The current quest is still identifiable through contrast, outline, and the
  restrained `#91A39F` accent.
- Course structure, progression state, and lesson actions are unchanged.

# Build 1007 title hierarchy audit

Date: 2026-07-20

## Scope

This round checked the current course route, lesson, code replay, concept ledger,
replay calendar, and agent entry scenes from a fresh offscreen render. The main
remaining visual regression was the large Chinese lesson title: the CJK bitmap
face produced jagged strokes and a duplicated-looking edge while nearby Chinese
copy used the regular interface face.

## Change

- Pixel typography is now reserved for Latin machine labels, project names,
  agent names, route codes, and counters.
- Chinese headings use the antialiased interface face at every size.
- The restrained accent glow remains available without changing the text face.
- Project-transition titles re-evaluate typography after the real project name
  replaces the initial placeholder.

## Evidence

- `lesson-before.png`: previous large CJK bitmap title.
- `lesson-after.png`: readable wide lesson view.
- `lesson-after-narrow.png`: narrow viewport with no clipping or overlap.
- `course-route-after.png`: the surrounding course palette and Latin pixel
  protocol labels remain unchanged.

## Verification

- Focused typography and lesson tests: `61 passed in 0.67s`.
- Full test suite: `813 passed in 22.29s`.
- Full scene renderer completed successfully into an isolated output directory.
- Physical pointer testing was not repeated in this round because macOS was
  locked; the prior installed Build 1005 remains the last physically launched
  artifact.

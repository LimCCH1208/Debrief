# Build 844 Teaching Repair Audit

This round keeps teaching inside the course quest after the character-teacher
system was removed.

## Behavior

- A wrong answer keeps the project evidence visible and opens a smaller repair
  exercise instead of taking XP or resetting progress.
- Retry generation uses the same selected provider and the shared teaching
  harness as course generation.
- Generated repair exercises are rejected when they repeat the source answer,
  expose the answer in the hint, omit required options, or fail to explain the
  reasoning.
- At the highest support level, `拆开这个卡点` decomposes the evidence into
  execution order and result destination without introducing a virtual teacher.

## Visual Evidence

- `01-miss-keeps-evidence.png`
- `02-small-repair-and-evidence-reset.png`
- `03-repair-complete.png`
- `04-repair-success-pulse.gif`
- `05-live-build844-course-map.jpg`

The implementation and these checks are included in the superseding Build 845
package.

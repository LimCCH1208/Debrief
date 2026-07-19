# Build 932 Course Palette Audit

## Scope

Review the visible course-map state at desktop width and remove the saturated
blue treatment without changing the course structure, copy, or interaction.

## Flow

1. Open the current project course route. Health before: visually functional,
   but the full-width cyan field and bright blue CTA competed with the lesson.
2. Read the recommended mission and daily goal. Health after: the content is
   the strongest signal; silver-sage state accents remain distinguishable.
3. Continue the recommended mission. Health after: the action stays visible as
   a dark graphite command with a restrained focus edge.

## Changes

- Replaced the chapter-one cyan with a low-saturation silver-sage signal.
- Removed the blue cast from the course-map base and header fields.
- Replaced blue-white route highlights with the app's warm foreground tone.
- Reduced the launch button from a filled accent block to a graphite action.
- Kept the keyboard focus ring so keyboard navigation remains visible.

## Evidence

- `01-before.png`: user-visible installed Build 923 state.
- `02-after.png`: current source rendered at `1400 x 920` with reduced motion.

Screenshot review can verify hierarchy and color balance. Keyboard focus,
screen-reader output, and hover/pressed states still require runtime checks.

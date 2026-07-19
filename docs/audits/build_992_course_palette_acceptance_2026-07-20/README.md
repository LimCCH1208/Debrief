# Build 992 Course Palette Acceptance

This audit re-renders the current course quest surface after the earlier report
that its saturated blue gradient and primary action looked cheap and detached
from the graphite application shell.

## Current Result

- The large electric-blue action surface is absent.
- The main route uses graphite and near-black fields; progression is carried by
  mist silver, muted eucalyptus, and a small amount of aged brass.
- The action remains discoverable through border, icon, weight, and placement
  instead of a high-saturation fill.
- Chapter identity changes through low-alpha fields and route details rather
  than full-width colored panels.
- The same hierarchy remains legible in the `1040 x 760` narrow render.

## Pixel Check

The `1400 x 920` render contains `1,288,000` pixels. Under the audit threshold:

- bright strongly blue pixels: `0`
- high-saturation bright pixels: `0`

This is a regression signal rather than a perceptual-quality score. The visual
acceptance image remains the authority for composition and hierarchy.

## Evidence

- `course-route-current.png`: current `1400 x 920` course route.
- `course-route-narrow.png`: current `1040 x 760` layout.
- `report.json`: source revision, palette tokens, pixel thresholds, and hashes.
- Full deterministic UI render suite: passed.
- Course-map interaction and palette regression test: passed.

No source UI change was needed in this round: the current Build 992 source
already contains the restrained palette. This audit records that fact so a
future high-saturation regression is visible and reviewable.

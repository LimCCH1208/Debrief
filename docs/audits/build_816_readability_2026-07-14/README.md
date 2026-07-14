# Build 816 readability audit

Scope: close the remaining low-contrast metadata and long-path risks without changing the approved layout, motion, or data flow.

## Evidence

- `01-concept-metadata.png`: concept instructions, metric labels, and state labels remain secondary but readable on the learning workspace.
- `02-long-path-header.png`: a deep project path renders with the complete identity at a wide desktop width.
- `03-long-path-narrow.png`: the same path uses middle elision at 900 px while preserving the source prefix and filename; the full path remains in the tooltip.

## Contrast

- `FG_DIM` against the four learning workspace surfaces measures from 7.10:1 to 8.30:1.
- Concept state labels at alpha 214 measure at least 5.92:1 on `WORKSPACE_PANEL` for pending, learning, and mastered tones.
- Decorative rails, source codes, and inactive pixels remain on the faint tier.

## Verification

- Focused UI tests: `29 passed`.
- Full suite: `511 passed`.
- Local QA DMG: `dist/qa/debrief-0.1.0-816-arm64-local-qa.dmg`.
- SHA-256: `4d317307ce1cd8d70a6fe8d8937afeb4280a03b927de35a11a33f6bc6fc41156`.

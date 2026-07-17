# Build 915 evidence-backed mastery receipt

Date: 2026-07-17

## Product gap

The lesson settlement named `EVIDENCE`, `MEMORY`, and `NEXT ROUTE`, but left all
three columns empty. The body copy asserted mastery while the visible receipt did
not show which code evidence justified it, which concept was mastered, or where
the learner would go next.

## Implemented behavior

- every lesson settlement now carries three provider-neutral receipt values:
  the first real code reference and line, the mastered concepts, and the next
  unlocked lesson
- a completed course replaces the next lesson with `整条课程已完成`
- the visual label now says `CONCEPT` instead of the inaccurate `MEMORY`
- long file names wrap within the evidence column on narrow windows
- the same receipt values are included in the overlay and focused command's
  accessibility descriptions
- the settlement remains learner-controlled and does not dismiss on a timer

## Verification

- focused quest and curriculum regression: `52 passed`
- full suite and package gate: `685 passed`
- wide and `860 x 720` narrow receipts visually inspected
- installed `/Applications/debrief.app`: Build `915`, arm64
- package launch, reinstall, database preservation, exercise sandbox, quest,
  five-route product flow, model failure/recovery, and DMG CRC gates: passed
- foreground idle power: `4.051%` of one core, `260.281 MB` peak RSS,
  `0.047 MB` RSS growth, three active visual timers
- native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`
- local QA DMG SHA-256:
  `37541874386fba8c623652e2e78eb208e97ae9c0e00114be8f7e52bb6b580661`

## Evidence

- `01-before-empty-receipt.png`
- `02-mastered-receipt-wide.png`
- `03-mastered-receipt-narrow.png`
- `04-before-after-comparison.png`
- `qa-manifest.json`
- `idle-power.json`
- `native-crash-gate.json`
- `dmg.sha256`

The current Mac session was locked during the live interaction audit, so this
round uses deterministic current-code renders plus the packaged flow gates. The
installed Build 915 launch and process state were verified from the terminal;
the next unlocked-session audit should repeat the settlement click path through
macOS Accessibility.

Formal distribution remains blocked by the missing Developer ID identity, Apple
notarization profile, first GitHub-hosted arm64 run, and a paid real-provider
acceptance chain. Those external gaps are not represented as completed.

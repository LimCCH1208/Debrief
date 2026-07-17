# Build 914 blocking quest beat and startup audit

Date: 2026-07-17

## Product gaps

Build 911 displayed a blocking quest introduction above the course map, but the
covered lesson controls remained exposed to macOS Accessibility. The overlay's
custom-painted mission copy also had no native reading target after the lesson
content was isolated.

The installed ad-hoc app could additionally stall before the first Qt window
while macOS Keychain waited inside `SecItemCopyMatching`. A stale QA signature
must not turn credential recovery into an unbounded startup wait or an
authentication prompt.

## Implemented behavior

- blocking story and settlement beats temporarily remove the covered course
  controls from the visual and accessibility trees
- transient success feedback still appears over the live course context
- dismissing a blocking beat restores the course controls
- the focused `进入关卡` command exposes the complete mission title and body to
  VoiceOver instead of only exposing the button label
- Keychain reads explicitly reject authentication UI and return after a bounded
  timeout; the app continues to model setup when a stale item cannot be read
- no plaintext secret fallback was added

## Verification

- full suite: `684 passed`
- installed macOS accessibility tree inspected at the first blocking beat
- installed `/Applications/debrief.app`: Build `914`, arm64
- package launch, reinstall, database preservation, exercise sandbox, quest,
  five-route product flow, model failure/recovery, and DMG CRC gates: passed
- foreground idle power: `3.297%` of one core, `261.531 MB` peak RSS,
  `0 MB` RSS growth, three active visual timers
- native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`
- local QA DMG SHA-256:
  `f208149f377d10fafb6d02e78d90f39da66fb83c88e00f7cc4bc40ad43b78fa1`

## Evidence

- `01-blocking-beat-before.png`
- `02-blocking-beat-isolated.png`
- `03-transient-feedback-keeps-course.png`
- `04-installed-blocking-beat.png`
- `installed-ax-tree.txt`
- `qa-manifest.json`
- `idle-power.json`
- `native-crash-gate.json`
- `dmg.sha256`

Formal distribution remains blocked by the missing Developer ID identity, Apple
notarization profile, first GitHub-hosted arm64 run, and a paid real-provider
acceptance chain. Those external gaps are not represented as completed.

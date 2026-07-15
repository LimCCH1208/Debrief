# Build 834 verification

Date: 2026-07-15

## Confirmed defects

- Curriculum motion timers existed but `CurriculumView`, the project handoff rail,
  and the live model queue never started them when shown. The shipped scene was
  therefore static.
- Teacher event motion lasted 620 ms and moved a 50 px portrait by roughly 4 px,
  which was not perceptible in normal use.
- The teacher cue drew a square halo and border around an already transparent
  portrait, making the character look like a rectangular sticker.
- A cancelled first project import could publish the project row before concepts
  and Agent history had finished, leaving an incomplete index that later looked
  reusable.

## Changes

- One visible-only 132 ms curriculum clock now drives the route, endpoints,
  generation queue, and lesson nodes. Child clocks remain stopped, preserving the
  existing active-timer budget.
- Teacher events use an event-specific 1080 ms one-shot pose: observe, challenge,
  reframe, confirm, and part completion have distinct displacement, lift, scale,
  and settling motion.
- The top teacher portrait is rendered from the existing alpha cutout without a
  square frame. Dialogue now has a full-width second row and enough height for all
  current teacher lines without elision.
- Project metadata, concepts, and Agent history are committed in one SQLite
  transaction only after scanning and parsing complete.

## Evidence

- `538 passed` from `scripts/package-mac-qa.sh`.
- Main-window integration test proves `part_completed` opens the visible animated
  teacher overlay and that early/action frames differ.
- Timer regression test proves the shared phase advances while visible, child
  timers remain stopped, and the shared timer stops when hidden.
- A motion-enabled 180-second full-workflow soak completed 671 primary-route
  transitions, four teaching workers, two panel threads, and three teacher-event
  cycles with zero widget growth, zero retained dialogs, and no errors. RSS grew
  7.75 MB after warmup against a 48 MB limit.
- The soak harness now verifies successful chat text instead of treating the
  recovery surface as completion. Sandbox results are reported separately as
  success or an explicit outer-sandbox safe block; this run recorded one real
  chat success and one expected `sandbox-exec` safe block.
- DMG mount, app launch, installed-copy restart, and exercise sandbox smoke passed.
- Bundle: `0.1.0 (834)`.
- DMG SHA-256: `47354d6b3bef0011538e08a48cde5127e893d3092db94bb626d048dcd7511694`.

## Visual artifacts

- `teacher-motion.gif`: in-course teacher cue and route movement.
- `teacher-motion-mid.png`: unframed teacher cue at the action apex.
- `teacher-part-complete.gif`: full-app Part completion entrance.
- `teacher-part-complete-mid.jpg`: full-app completion frame.
- `runtime-soak-3m.json`: motion-enabled resource and workflow report.

The Mac desktop was locked during final GUI automation, so visual acceptance uses
real offscreen Qt frames from the same source plus the packaged app smoke results.
Developer ID signing and Apple notarization remain release-account boundaries.

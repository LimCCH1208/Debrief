# Build 1142 Runtime Retirement

## Product issue

Switching lessons, switching projects, or closing debrief while a checkpoint
sandbox was still running could remove the exercise widget after a fixed
one-second wait. The page then stopped tracking its `QThread`, which left a
race between Qt object destruction and sandbox completion.

## Change

- Running checkpoint widgets are hidden and retained when their lesson leaves
  the screen.
- The page continues to cancel, wait for, and report those retired workers.
- A widget is released only after its runtime receipt has been emitted and its
  thread has settled.
- The classic black-and-graphite two-column course route remains unchanged.

## Evidence

- Source commit: `a91a15e`
- Full source suite: `922 passed`
- Real QThread lesson-switch regression: passed
- Installed product-flow smoke: passed
- Live-model failure, retry, grading, settlement, and separate-process resume:
  passed
- Exercise sandbox smoke: passed
- Native crash gate: passed
- Idle power gate: passed (`3.706%` of one core, `0.016 MB` RSS growth)
- Installed bundle: `/Applications/debrief.app` (`CFBundleVersion=1142`)
- QA DMG: `dist/qa/debrief-0.1.0-1142-arm64-local-qa.dmg`
- SHA-256: `e5812731cb72efc3dd622a791893bf58e5d11b49a35b4468c740db8d70e70aa4`
- Screenshot: `01-installed-course-route.jpeg`

The screenshot is intentionally visually uneventful: this round removes a
runtime crash race without adding another interface layer or changing the
restored course design.

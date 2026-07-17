# Build 908 daily learning signal

Date: 2026-07-17

## Problem

The database already persisted meaningful daily learning events and streaks, but
the course map reduced that state to a tiny `TODAY 0/1` diagnostic string. It did
not tell a beginner what counted, and it did not visibly respond when a real
checkpoint completed.

## Product decision

The map now presents one low-pressure daily challenge:

- before progress: complete one prediction or code validation
- after progress: state that today's route is lit and explicitly permit stopping
- show the persisted daily count and streak without lives, punishment, currency,
  a leaderboard, or a synthetic reward
- animate once only when a newly inserted learning event advances the state
- restore completed state silently on launch, navigation, and duplicate grading

The daily signal remains visually subordinate to the project-specific next
mission. It uses a short color response and five small signal particles instead
of turning the whole workspace into a game screen.

## Research applied

- [Swift Playground](https://developer.apple.com/swift-playground/) connects
  guided challenges to real Swift code and immediate visible results.
- [Duolingo's guided path](https://blog.duolingo.com/new-duolingo-home-screen-design/)
  makes the next useful lesson obvious and integrates practice into forward
  progress.
- [Duolingo's streak experiment](https://blog.duolingo.com/improving-the-streak/)
  found that one completed lesson should establish the daily habit separately
  from a larger daily goal.
- [Mimo's redesigned path](https://mimo.org/blog/meet-your-new-learning-path)
  integrates required challenges into the ordered learning route while
  preserving existing progress.

debrief applies the shared learning mechanism, not their visual skins: one clear
next action, real execution evidence, a small daily success threshold, and
persisted progress.

## Verification

- state copy is produced by the pure `daily_quest_signal()` contract
- the controller requests animation only for newly inserted learning events
- duplicate grades and restored state remain static
- the pulse has no idle timer or continuous animation
- active, completion midpoint, completed, and narrow layouts render without
  clipping or overlap
- targeted gameful-learning suite: `90 passed`
- full suite: `676 passed`
- source quest-flow smoke: passed
- packaged quest flow, product flow, live-model recovery, relay, and sandbox
  smokes: passed
- native crash gate: passed for `debrief` and `debrief-exercise-worker`
- idle motion gate: `4.618%` of one core, `278.531 MB` peak RSS, `0 MB`
  RSS growth
- local QA DMG: Build `908`, SHA-256
  `e2759810971fb0c46682a9d20792cc45dc545a8427919af18fe93bdea6cdaafd`
- installed `/Applications/debrief.app`: Build `908`, ad-hoc signature verified,
  launched with no new macOS crash report
- rollback copy: `build/install-backups/debrief-build907-pre908-20260717-152017.app`

## Evidence

- `01-course-map-daily-active.png`
- `02-daily-signal-complete.gif`
- `02-daily-signal-complete-mid.png`
- `03-course-map-daily-complete.png`
- `03b-course-map-daily-complete-narrow.png`
- `qa-manifest.json`
- `idle-power.json`
- `native-crash-gate.json`
- `dmg.sha256`

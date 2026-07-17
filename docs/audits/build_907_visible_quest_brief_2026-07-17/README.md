# Build 907 visible quest brief

Date: 2026-07-17

## Problem

debrief already computed the current quest, micro-goal, project-evidence count, estimated time, and action label. That brief was rendered inside the lesson page while the course map was the visible page, so learners saw a route but not the single next action.

## Product decision

The course map now keeps one persisted next mission visible above the route. It shows:

- the exact lesson selected from saved game state
- one deliberately small learning goal
- estimated time, project-evidence count, and key concepts
- one start or resume command wired to the existing lesson flow

The command opens the existing project-specific mission beat, then continues through observe, predict, sandbox verification, repair, settlement, and unlock. No decorative progress or synthetic reward was added.

## Research applied

- [Duolingo's path redesign](https://blog.duolingo.com/new-duolingo-home-screen-design/) makes the recommended sequence and built-in practice the default instead of asking learners to choose among many branches.
- [Swift Playground](https://developer.apple.com/swift-playground/) gives each challenge a concrete goal and makes real code produce an immediate visible result.
- [Mimo's path redesign](https://mimo.org/blog/meet-your-new-learning-path) focuses the path on currently relevant content and integrates mandatory challenges into the sequence.

debrief adopts the shared principle, not the surface styling: one obvious next task, short interactive checkpoints, visible consequences, and preserved progress. It deliberately avoids punitive lives, social leagues, and rewards disconnected from verified learning.

## Verification

- current mission is derived from persisted `learning_node_state`
- locked lessons remain disabled
- the visible command opens the same controller-backed lesson route as a map node
- wide and narrow layouts retain readable text without clipping
- the existing animated mission opening remains the transition into the lesson
- Agent discovery now observes shutdown requests inside source and trace-file loops; the close-race regression passed 10 consecutive runs
- full suite: `674 passed`
- installed Mac app: `/Applications/debrief.app`, Build 907, arm64, ad-hoc signature verified
- local QA DMG: `debrief-0.1.0-907-arm64-local-qa.dmg`, SHA-256 `0ad6c219453211ebf2ee76b901aa9447005c5e3abf50f24b558f1d582549fbfe`
- idle motion gate: 3 active visual timers, 4.263% of one CPU core, 278.312 MB peak RSS, 0 MB growth
- package, installed launch, product flow, quest flow, model-outage recovery, exercise sandbox, and native crash gates passed

## Evidence

- `01-course-map-wide.png`: visible current mission at desktop width
- `02-course-map-narrow.png`: the same persisted mission without text clipping
- `03-mission-opening.png`: the animated transition launched by the mission command
- `qa-manifest.json`: package and installed-app contract
- `idle-power.json`: foreground-motion resource measurements
- `native-crash-gate.json`: macOS crash-report gate

Build 906 was preserved at
`build/install-backups/debrief-build906-pre907-20260717-145638.app`. User data and
the project database were not replaced.

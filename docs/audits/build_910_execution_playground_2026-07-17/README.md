# Build 910 execution playground

Date: 2026-07-17

## Product gap

The checkpoint already compared a learner prediction with model and sandbox
evidence, but the result appeared as a three-column report. It explained the
answer after the fact without giving the learner the immediate, spatial cause
and effect that makes Swift Playgrounds and coding games engaging.

## Implemented behavior

- a checkpoint execution receipt now carries up to four bounded, real source lines
- the result surface becomes a compact code world only after a real grade event
- one signal travels through the actual L1-L4 nodes and materializes at the
  verified result
- a safe Python run uses bounded sandbox stdout; other languages remain explicitly
  labeled as course-model and project evidence
- a wrong answer opens one amber repair branch at the first divergence without
  losing XP or resetting progress
- code nodes expose their complete bounded line through hover tooltips
- reduced-motion mode resolves directly to the final state
- the animation is one `QVariantAnimation` lasting 920 ms and has no persistent
  timer
- the surrounding lesson, Agent homepage, and application shell stay restrained
- no virtual teacher, life system, random reward, currency, or decorative game
  inventory was added

## Power correction

The first Build 910 QA package correctly failed its foreground idle-power gate at
9.926% of one core. The failure exposed two existing homepage inefficiencies:

- the project intake signal repainted every 48 ms
- the outer shell timer woke on the Agent page even though that scene intentionally
  paints no shell animation

The final build preserves the same intake movement speed at a 96 ms refresh and
stops the no-op shell timer on the Agent page. The second package passed at 5.008%
of one core with three active visual timers, 274.578 MB peak RSS, and 0.062 MB RSS
growth.

## Verification

- focused execution, lesson, course, shell, and power behavior: `122 passed`
- final full suite: `679 passed`
- correct, repair, runtime-failure, 980 px, and 720 px visual states reviewed
- packaged quest, product, live-model recovery, relay, sandbox, mount, reinstall,
  and DMG verification gates: passed
- native crash gate: passed for `debrief` and `debrief-exercise-worker`
- installed `/Applications/debrief.app`: Build `910`, ad-hoc signature verified,
  launched with no new macOS crash report
- rollback copy: `build/install-backups/debrief-build909-pre910-20260717-163543.app`
- local QA DMG SHA-256:
  `aa166136139efdd2dd70927a63a8b403b52cc0d3d9d0be3654b197f2feeab8c7`

## Evidence

- `01-execution-playground.gif`
- `02-execution-playground-mid.png`
- `03-runtime-repair.png`
- `04-runtime-aligned.png`
- `05-runtime-failure-narrow.png`
- `qa-manifest.json`
- `idle-power.json`
- `native-crash-gate.json`
- `dmg.sha256`

The product decision and primary research sources are recorded in
`docs/research/playful_code_quest_interaction_2026-07-17.md`.

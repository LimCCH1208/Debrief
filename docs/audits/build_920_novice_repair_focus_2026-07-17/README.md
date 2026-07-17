# Build 920 novice repair focus audit

## Scope

This round validates the course-first path from a new local project to an
actionable repair checkpoint. It specifically checks that a beginner who gets
an understanding question wrong can immediately see what to repair, without
manually hunting below the fold.

## Findings and fixes

- `describe_state` questions used the generic title `描述变量变化`, even when
  the lesson was about program entry and execution order. Titles now derive
  from the lesson topic, with `说明入口与执行顺序` used for entry-point lessons.
- Empty explanation questions rendered an editor-like black box. Empty code
  evidence now omits the code viewport instead of implying a loading failure.
- Adding a repair question rebuilt the lesson and restored an obsolete scroll
  position. The lesson now locates the active checkpoint by its content-space
  coordinate and brings it into the visible viewport after layout settles.
- The final onboarding action displayed `开始复盘` but exposed a different
  accessibility name. Visible and accessible labels now match.

## Real App walkthrough

The packaged macOS app was launched with an isolated home and data directory,
then exercised through its native UI:

1. Opened the Codex source and imported a fresh one-file Python project.
2. Generated a five-part course map through an OpenAI-compatible local relay.
3. Entered Part 1 and submitted a deliberately wrong entry-point explanation.
4. Confirmed that the generated repair checkpoint became the visible main
   task, with its title, instruction, evidence and answer field on screen.
5. In the completed control journey, passed the understanding, transfer and
   sandbox checkpoints, received the quest settlement, and unlocked Part 2.

## Visual evidence

- `screenshots/01-understanding-checkpoint.png`: initial beginner checkpoint.
- `screenshots/02-repair-focused.png`: current Build 920 repair checkpoint in
  the main viewport after the wrong answer.
- `screenshots/03-quest-settlement.png`: completed quest and XP settlement.
- `screenshots/04-next-quest.png`: next quest unlocked on the course map.

## Verification

- Full test suite: `698 passed in 21.11s`.
- Product flow smoke: passed.
- Live model flow smoke: passed.
- Separate-process resume smoke: passed.
- DMG verification and installed launch: passed.
- Installed data and database preservation: passed.
- Idle power gate: passed at `3.277%` of one CPU core, `268.281 MB` peak RSS,
  and `0.016 MB` RSS growth during the sample.
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.

Package:

`dist/qa/debrief-0.1.0-920-arm64-local-qa.dmg`

SHA-256:

`e5472af403de6ad2baa54aa8a99290c78ec6c7ebc35c23a6e122992e3aea4faf`

## Residual observations

These observations were not changed in this tightly scoped release:

- The model picker can repeat a model's display name and ID when they are the
  same string.
- Switching the model does not yet explain clearly that an already generated
  local course needs `重新编排路线` before the new model affects it.
- The deterministic QA relay intentionally repeats some low-quality repair
  payloads, so quality-gate warnings for prefetched lessons can appear in QA
  logs. The app preserves the current quest and does not crash.

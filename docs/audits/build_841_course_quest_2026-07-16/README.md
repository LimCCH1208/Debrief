# Build 841 Course Quest Acceptance

## Scope

This round makes the course quest visible and learner-controlled instead of
adding another decorative layer:

- mission and settlement beats wait for explicit confirmation;
- teacher portraits use transparent cutouts and a visible entrance pose;
- correct-chain feedback uses a short one-shot animation;
- settlement names the mastered concepts and project evidence;
- teacher dialogue is taller and announced to macOS accessibility services;
- curriculum generation, grading, and repair keep the selected provider model.

## Product Loop

`course map -> mission dialogue -> lesson evidence -> instant feedback -> repair
or chain -> mastery receipt -> next quest`

The loop deliberately avoids lives, random loot, forced ranking, and streak-loss
punishment. Wrong answers retain progress and narrow the next action.

## Rendered Evidence

- `01-course-map.png`: full-width route surface and one recommended quest.
- `02-mission-entry.gif`: 14-frame teacher/mission entrance ending on an explicit
  `进入关卡` command.
- `03-chain-feedback.gif`: 14-frame consecutive-correct response ending on an
  explicit `继续` command.
- `04-mastery-receipt.png`: concept/evidence mastery receipt and next-quest action.
- `05-installed-mac-mission.jpeg`: `/Applications/debrief.app` Build 841 with a
  long real-project mission title wrapped without colliding with the story copy.

Both GIFs are 1400 x 920. Their first and final frames differ by more than 12
mean channel levels, confirming visible motion rather than duplicated frames.

## Verification

- Full suite: `546 passed in 12.25s` inside the packaging workflow.
- Installed app: `0.1.0` Build `841`, arm64, ad-hoc signature verified.
- The installed mission remains visible after 2.2 seconds and is dismissed by
  Return; the pending model setup action remains available afterward.
- Dist and `/Applications` executable SHA-256 values match.
- Local QA DMG SHA-256:
  `4d56e304aaa6bc7c443dbaf9c4422b8ac28fac9e0d334039ea7b49813cca9f2c`.

## Research Translation

The implementation uses the documented learning mechanics behind Duolingo's
linear path, adaptive difficulty, difficult-exercise framing, targeted practice,
and behavior-timed character feedback. It also uses Exercism's short concept
exercise and prerequisite model. No visual assets, characters, or branded
expression are copied.

- https://blog.duolingo.com/duolingo-101-how-to-learn-a-language-on-duolingo/
- https://blog.duolingo.com/keeping-you-at-the-frontier-of-learning-with-adaptive-lessons/
- https://blog.duolingo.com/duolingo-difficult-exercises/
- https://blog.duolingo.com/guide-to-duolingo-practice-hub/
- https://blog.duolingo.com/building-character/
- https://exercism.org/docs/building/product/concept-exercises

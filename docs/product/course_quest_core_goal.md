# Debrief Course Quest Core Goal

## Current Execution Boundary

Product completion comes before public distribution. The active workstream is
the installed learning experience: real project selection, model setup, course
generation, quests, code verification, recovery, and persisted progress.
GitHub publication, SPDX license selection, hosted release work, and public
launch preparation are deferred. Development remains versioned in the local Git
repository so every product iteration stays testable and reversible.

The virtual teacher system remains removed. Teaching quality must come from the
course structure, examples, evidence, practice, repair, and feedback itself.

## Product Definition

Debrief is a project-driven programming course, not a line-by-line code explainer.
The primary loop is:

`choose agent -> choose project memory -> generated course map -> ordered quest -> evidence checkpoint -> practice -> unlock next quest -> spaced review`

Code lines, conversations, concepts, and replay history are evidence used inside a
quest. They are not competing primary workflows.

## Required Product Behavior

1. The app opens on the Agent chooser; selecting an Agent project generates or restores one complete ordered course map.
2. Project-dependent navigation and rescan actions stay unavailable until an Agent project is selected.
3. A learner sees the course map before entering an individual lesson.
4. Exactly one unfinished lesson is the recommended next quest.
5. Later lessons are visibly locked until the previous quest is archived.
6. Completing verified exercises archives the current quest and unlocks the next.
7. Quest state, XP, mastery, repair level, and review dates survive app restarts.
8. Opening code evidence always preserves a clear route back to the active quest.
9. Teaching signals react to real quest events; animation never substitutes for state.
10. Exercise wording matches the actual concept being checked; a generic reasoning
    prompt must not silently inherit labels or examples from an unrelated topic.

## UX Principles

- Use Duolingo's clarity of a single next action, short checkpoints, visible route
  progress, and immediate positive feedback without copying its visual assets.
- Keep the application shell restrained, but allow brighter playful contrast inside
  state-bound quest moments where real code changes a visible result. The contrast
  must explain cause and effect, not decorate every page.
- Do not use lives, random rewards, forced leaderboards, shame, or streak loss.
- A wrong answer preserves progress and starts a smaller repair checkpoint.
- A locked quest remains inspectable enough to explain its prerequisite, but it
  cannot start until the backend unlock condition is true.

## Acceptance Evidence

- A fresh three-lesson course persists `available, locked-risk, locked-risk`.
- Completing lesson one persists `archived, available, locked-risk`.
- Restarting the Mac app preserves the Agent chooser as the homepage; selecting an indexed project opens its course map without rescanning.
- Before project selection, only project memory and global configuration actions are operable.
- The course map appears before lesson content and names the recommended next quest.
- Clicking a locked quest does not start lesson generation.
- Full tests, a real packaged-app walkthrough, and an arm64 Mac build pass.
- The packaged walkthrough deliberately includes one wrong answer, a generated
  same-type repair, settlement, next-quest unlock, and restart recovery.
- The frozen live-model gate completes that walkthrough through the production
  Qt onboarding, exercise widgets, controller workers, settlement action, and
  persisted course map; engine-only state manipulation is not sufficient.

## Complete Quest Loop Gate

The course system is not considered delivered when it only shows XP, a streak,
or lesson labels. A releasable build must visibly complete this loop:

`course map -> story beat -> evidence checkpoint -> instant result -> repair or
chain feedback -> lesson settlement -> map reveal -> restart recovery`

The first implementation slice must include:

1. A full-width scrollable route with large alternating nodes and one recommended quest.
2. A project-derived opening beat before lesson content.
3. Different one-shot animation states for correct, chain, repair, and completion.
4. No automatic 720 ms jump that hides completion or steals the learner's choice.
5. A persisted quest run containing checkpoint, chain, best chain, mistakes, and beat.
6. Wrong answers opening a smaller repair route without lives, XP loss, or progress reset.
7. Reduced-motion behavior and hidden-page timer suspension.
8. A graded checkpoint turns its real code lines and runtime receipt into one
   visible execution route; unexecuted code must never be presented as a run.
9. The execution route derives state, branch, loop, and call structure from the
   actual exercise source. Static structure may shape the scene, but it must not
   claim an unobserved branch choice or iteration count.

## Current Delivery Target

The course quest is complete only when a learner can finish this observable loop
in the installed Mac app without guessing what to do next:

`map -> explicit mission brief -> one observable concept -> two short checks ->
targeted repair when needed -> transfer check -> mastery receipt -> next quest`

- Story and settlement beats wait for the learner's confirmation; they do not
  disappear on a timer.
- Knowledge-route motion has a visible entrance, response, and completion state,
  while reduced-motion mode resolves immediately to the final state.
- Debrief teaches proactively with an intuitive example, real project evidence,
  a prediction or verification step, and a smaller repair action after mistakes.
- Each settlement names the concept and project evidence that justified mastery.
- A selected provider model remains the selected model throughout generation,
  grading, repair, and chat; the harness must not silently substitute a model.
- Wrong answers preserve progress and produce a smaller next action, never lives,
  shame, random loot, or a paid recovery gate.
- Teaching stays in the course, evidence, practice, repair, and settlement flow;
  no virtual character teacher, avatar dialogue, or character portrait is shipped.

The implementation borrows the learning mechanics, not Duolingo's artwork or
brand expression. Official references also include its adaptive frontier,
difficult-exercise framing, practice hub, and character-feedback timing, plus
Exercism's concept exercise prerequisites and short, testable practice units.

- https://blog.duolingo.com/keeping-you-at-the-frontier-of-learning-with-adaptive-lessons/
- https://blog.duolingo.com/duolingo-difficult-exercises/
- https://blog.duolingo.com/guide-to-duolingo-practice-hub/
- https://exercism.org/docs/building/product/concept-exercises

This gate is informed by Duolingo's documented linear path, embedded stories and
spaced practice, its character state-machine work, and its measured retention
experiments around streak feedback. It also follows Duolingo's later product
lesson that practice quality should be measured separately from raw XP grinding.

Primary references:

- https://blog.duolingo.com/new-duolingo-home-screen-design/
- https://blog.duolingo.com/building-character/
- https://blog.duolingo.com/world-character-visemes/
- https://blog.duolingo.com/how-duolingo-streak-builds-habit/
- https://blog.duolingo.com/improving-the-streak/
- https://blog.duolingo.com/time-spent-learning-well/
- https://blog.duolingo.com/duolingo-energy/

# Debrief Course Quest Core Goal

## Product Definition

Debrief is a project-driven programming course, not a line-by-line code explainer.
The primary loop is:

`agent/project memory -> generated course map -> ordered quest -> evidence checkpoint -> practice -> unlock next quest -> spaced review`

Code lines, conversations, concepts, and replay history are evidence used inside a
quest. They are not competing primary workflows.

## Required Product Behavior

1. Importing a project generates or restores one complete ordered course map.
2. A learner sees the course map before entering an individual lesson.
3. Exactly one unfinished lesson is the recommended next quest.
4. Later lessons are visibly locked until the previous quest is archived.
5. Completing verified exercises archives the current quest and unlocks the next.
6. Quest state, XP, mastery, repair level, and review dates survive app restarts.
7. Opening code evidence always preserves a clear route back to the active quest.
8. Teachers react to real quest events; animation never substitutes for state.

## UX Principles

- Use Duolingo's clarity of a single next action, short checkpoints, visible route
  progress, and immediate positive feedback without copying its visual assets.
- Keep Debrief's restrained black-field, pixel-title, and cold-accent language.
- Do not use lives, random rewards, forced leaderboards, shame, or streak loss.
- A wrong answer preserves progress and starts a smaller repair checkpoint.
- A locked quest remains inspectable enough to explain its prerequisite, but it
  cannot start until the backend unlock condition is true.

## Acceptance Evidence

- A fresh three-lesson course persists `available, locked-risk, locked-risk`.
- Completing lesson one persists `archived, available, locked-risk`.
- Restarting the Mac app restores the latest project and opens its course map.
- The course map appears before lesson content and names the recommended next quest.
- Clicking a locked quest does not start lesson generation.
- Full tests, a real packaged-app walkthrough, and an arm64 Mac build pass.

# Build 838 Course Quest Acceptance

## Delivered Loop

`course map -> project story beat -> lesson evidence -> grade feedback -> repair or
correct chain -> lesson settlement -> map reveal -> persisted restart state`

- The course route is now the first screen instead of a narrow lesson list.
- Large alternating waypoints show archived, current, repair, review, and locked states.
- One meaningful checkpoint completes the positive-only daily quest; misses do not
  remove XP, streak, or route progress.
- Lesson opening uses the real lesson title, code-evidence count, and first concept
  to create a short story beat without another provider request.
- Correct, three-correct chain, partial/wrong repair, repair completion, and lesson
  completion have distinct one-shot feedback.
- Lesson completion no longer auto-opens the next lesson after 720 ms. The learner
  sees settlement, returns to the map, and chooses the revealed next waypoint.
- SQLite persists beat, checkpoint, current/best chain, and mistake count in
  `learning_quest_run`.

## Visual Evidence

- `01-course-map.png`: deterministic 1400x920 full route.
- `02-chain-feedback.gif`: 13-frame event-driven teacher feedback.
- `03-story-beat.png`: project-derived mission opening inside the lesson route.
- `04-real-mac-course-map.png`: packaged Build 838 running on macOS with the real
  `screen-assistant` 23-lesson course.

## Verification

- `543 passed in 11.12s`
- PyInstaller target: `macOS arm64`
- Bundle version: `0.1.0 (838)`
- DMG verified by `hdiutil`
- Exercise sandbox smoke passed
- Installed replacement launched twice with user data and database preserved
- Real packaged UI: opened the current waypoint, exposed model-required recovery,
  and returned through the visible `返回课程路线` command without process exit
- All 23 real `screen-assistant` waypoints are native macOS accessibility buttons;
  locked nodes expose their full title and prerequisite state without starting work

DMG:

`dist/qa/debrief-0.1.0-838-arm64-local-qa.dmg`

SHA-256:

`ee0e747bf09ae4a02dfed0edb191d685d37a3cb642020690d272b3aae0fc038b`

## External Release Gates

- The local QA build is ad-hoc signed and not notarized.
- A real paid-provider answer/repair/lesson-complete walkthrough still requires a
  configured provider credential and remains part of the active delivery goal.
- Manual VoiceOver acceptance and GitHub arm64 CI remain release gates.

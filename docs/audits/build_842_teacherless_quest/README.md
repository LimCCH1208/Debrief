# Build 842 Teacherless Quest Audit

## Scope

- Removed the character-teacher product layer from settings, onboarding,
  curriculum, replay chat, checkpoint feedback, celebration, and packaging.
- Preserved provider-neutral teaching prompts, evidence-first explanations,
  adaptive repair exercises, and course-first progression.
- Replaced character reactions with event-driven knowledge signals and one-shot
  route animations.
- Preserved the keyboard and accessibility fixes completed in the same round.

## Evidence

- `course-map.png`: course-first route with one recommended next quest.
- `learning-signal-repair.png`: repeated mistakes shrink to one evidence split.
- `course-complete.png`: verified knowledge routes converge without character art.
- `quest-complete.gif`: 24-frame, one-shot route reveal; no continuous idle loop.

## Verification

- Full test suite: `541 passed`.
- Deterministic UI renderer: completed successfully with an isolated output path.
- Animation-enabled 180-second soak: `634` route transitions, `4` teaching
  worker threads, `2` panel threads, `3` learning-signal cycles, `0` errors,
  `0` widget growth, `0` retained dialogs, and `5.094 MB` RSS growth after
  warmup. Full evidence is in `soak-180s.json`.
- Live packaged-App walkthrough on the real `screen-assistant` project covered
  project memory, the 23-node course map, code evidence, the concept ledger,
  replay trail, a locked quest, and the external-model picker. The locked quest
  explained its prerequisite without starting a model call; the model picker
  opened and cancelled without changing credentials; the process remained alive
  and macOS produced no new debrief crash report. Evidence is saved as
  `live-*.png` in this directory.
- macOS arm64 package: Build 842.
- DMG checksum: valid.
- Frozen app smoke, mounted-DMG smoke, installed-copy smoke: passed.
- Exercise sandbox smoke: passed.
- Foreground GUI automation completed after unlock; every inspected route stayed
  responsive and the packaged process remained alive.

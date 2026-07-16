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
- macOS arm64 package: Build 842.
- DMG checksum: valid.
- Frozen app smoke, mounted-DMG smoke, installed-copy smoke: passed.
- Exercise sandbox smoke: passed.
- GUI automation could not inspect the foreground window because macOS was
  locked. This is an acceptance gap, not an observed application failure.

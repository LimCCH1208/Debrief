# Build 1025 course generation timeout recovery

## Reproduction

The installed Build 1017 opened the `fitness-assistant` TypeScript course and
failed the current lesson at 60 seconds. The log showed `TimeoutError` inside
the streamed response while a second speculative `local_02` request continued
retrying in parallel.

## Fix

- Replace the single 60-second whole-stream timeout with three independent
  limits: 90 seconds to first content, 60 seconds of stream inactivity, and a
  360-second total safeguard.
- Preserve the existing bounded retry behavior before the first token, while
  never replaying a stream after partial content has been shown.
- Run lesson-detail generation serially. A user-facing lesson cancels unrelated
  speculative prefetch work, and the next lesson starts only after the current
  request finishes.
- Use accurate recovery copy when a partially generated stream stalls.

## Verification

- Focused model and curriculum suites: `122 passed`.
- Clean detached-worktree package: all `825` collected tests passed.
- Local QA DMG: Build `1025`, arm64, ad-hoc signature, SHA-256
  `57a416cca95101fbf45e4a76b75b3e6ce961984984634bb38fe97f70aabe7649d`.
- Package gates: product flow, quest flow, exercise sandbox, deterministic
  model flow, data persistence, native crash gate, and idle power gate passed.
- Foreground idle: `3.638%` of one core, `0.016 MB` RSS growth.
- Real-state compatibility: `11` projects and `9` providers discovered;
  source database unchanged; no residual process or native crash.
- `/Applications/debrief.app` now reports Build `1025`. Build `1017` is kept at
  `/Applications/debrief.app.build1017-backup-20260720-132952`.

## Credential boundary

The local QA build uses an ad-hoc signature. A Keychain item owned by Build
1017 therefore remains inaccessible to Build 1025 (`-25293`) without prompting
or plaintext fallback. The learner must re-enter the provider key for the
current QA session; a later ad-hoc build may require it again. A stable public
release requires Developer ID signing and notarization.

## Visual evidence

![Installed Build 1025](01-installed-build-1025.png)

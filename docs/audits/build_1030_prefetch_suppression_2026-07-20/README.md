# Build 1030 failed-prefetch suppression

## Problem

When a speculative lesson failed the teaching-quality gate, debrief silently
retried the same lesson after restoring the course. Reopening the app could
therefore spend another model request on work that had already failed without
helping the learner's current checkpoint.

## Fix

- Persist failed background lesson IDs with the curriculum.
- Skip those lessons during later speculative prefetch, including after a
  separate app process restores the course.
- Clear the suppression when the learner explicitly opens that lesson, so a
  deliberate retry still works.
- Extend the frozen live-model gate to fail if a suppressed lesson is prefetched
  again after restart.

## Verification

- Focused curriculum, delivery, and live-model suites: `89 passed`.
- Clean detached-worktree package: all `828` collected tests passed.
- Installed app: `/Applications/debrief.app`, Build `1030`, native arm64;
  strict ad-hoc signature verification passed.
- Local QA DMG SHA-256:
  `c649ac0e79e81a4810fa5886e2a84de7c10a7c16f60c1c5345fbf344907ae912`.
- Package gates passed: exercise sandbox, quest flow, product flow,
  deterministic live-model flow, same-process restore, separate-process
  restore, DMG install/overwrite, and native crash checks.
- Foreground idle gate: `2.255%` of one core, `0.172 MB` RSS growth.
- Real-state compatibility recovered `11` projects from `9` providers; both
  the source database and the isolated copy remained unchanged, with no
  residual process or native crash.
- The installed-app journey persisted `lesson_03` and `lesson_05` as failed
  prefetches, set `failed_prefetch_not_repeated=true`, preserved `55 XP`, and
  entered the next quest with its understanding and transfer checkpoints.
- Build `1025` remains available at
  `/Applications/debrief.app.build1025-backup-20260720-141026`.

## Product boundary

This round improves the installed product only. GitHub publication, licensing,
and public release work remain intentionally deferred while the learning flow
is still being polished.

## Visual evidence

The contact sheet follows the real installed flow: course map, injected network
failure, repair route, settlement, two restart modes, code-replay recovery, and
entry into the next lesson.

![Build 1030 installed product flow](product-flow/flow-contact-sheet.png)

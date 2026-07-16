# Build 872 real-model quest loop gate

## Scope

This round extends the frozen macOS live-model release gate from course
generation into one complete learning loop. The packaged application now has
to:

1. discover and select an OpenAI-compatible model;
2. generate a five-quest course map and the first beginner lesson over real
   HTTP and SSE;
3. accept a correct first checkpoint;
4. grade a deliberately wrong second checkpoint through the model path;
5. generate a distinct, same-type repair exercise and accept its answer;
6. award the repair XP bonus, archive the completed quest, and unlock exactly
   one next quest; and
7. close and reopen the database and curriculum cache without losing the
   archive, repair, XP, daily-quest, or unique-next-quest state.

This remains a provider-neutral teaching flow. No virtual teacher, portrait,
avatar, or character system is part of this release gate.

## Release coverage

- Source integration tests run the complete loop against a deterministic local
  OpenAI-compatible relay.
- `scripts/build-mac.sh` runs the gate against the newly frozen executable.
- Local QA packaging repeats it from the mounted DMG.
- The installed `/Applications/debrief.app` Build 872 passed the same complete
  loop after installation.
- The relay requires at least five streamed chat-completion requests, covering
  course map, lesson detail, grading, and repair generation rather than a
  shallow connectivity check.

## Visual evidence

No production UI styling changed in this round. macOS was locked during final
Computer Use acceptance, so these are deterministic offscreen renders from the
Build 872 production widgets rather than claims of a live click-through:

- [Model-generated repair queue](02g-lesson-repair-queue.png)
- [Course completion settlement](01d-course-complete.png)
- [Unique next quest after recovery](01c-curriculum-recovery.png)

## Verification

- Focused live-model, gameful-learning, and persistence tests: 23 passed.
- Full suite: 616 passed.
- Frozen build complete quest-loop gate: passed.
- Mounted-DMG complete quest-loop gate: passed.
- Installed `/Applications/debrief.app` complete quest-loop gate: passed.
- QA DMG: `dist/qa/debrief-0.1.0-872-arm64-local-qa.dmg`.
- SHA-256: `7a3e02a936ea5c5fb41a61e636fda8a23f75aed652f5ebf2cf9852a422c183d3`.
- Final live GUI click-through: not run because the Mac was locked.

# Build 871 frozen live-model release gate

## Scope

This round converts the provider-neutral teaching path into a release-blocking
acceptance check. The frozen macOS application now has to:

1. discover a model through an OpenAI-compatible `/v1/models` endpoint;
2. keep the selected model unchanged through LiteLLM;
3. generate a five-quest course map over real HTTP and SSE;
4. generate the first beginner lesson and pass the production quality gate;
5. grade an exercise through the model path; and
6. expose `skeleton`, `lesson_detail`, and `grade` progress tasks.

The deterministic QA relay listens only on a randomly assigned loopback port.
It records request metadata, never prompts or project code, and is stopped and
removed after each check.

## Release coverage

- Source integration test uses a real loopback HTTP server and LiteLLM stream.
- `scripts/build-mac.sh` runs the gate against the newly frozen executable.
- Local QA packaging repeats it from the mounted DMG.
- Signed release runs it before image creation and again from the verified
  distributed application.
- macOS CI runs the same wrapper against the archived arm64 application.
- `/Applications/debrief.app` Build 871 passed the gate after installation.

## Visual evidence

No production UI styling changed in this round. macOS was locked during final
Computer Use acceptance, so these are deterministic offscreen renders from the
Build 871 production widgets rather than claims of a live click-through:

- [External model route](35-model-picker.png)
- [Generated course route](01-curriculum-segments.png)
- [First teaching quest](02-lesson-segments.png)

## Verification

- Focused live-model, relay, packaging, and release tests: 35 passed.
- Full suite: 616 passed.
- Frozen build gate: passed.
- Mounted-DMG live-model gate: passed.
- Installed `/Applications/debrief.app` live-model gate: passed.
- QA DMG: `dist/qa/debrief-0.1.0-871-arm64-local-qa.dmg`.
- SHA-256: `ba5e85f00d841234fd8b410b2e4c2edcf8d8667fb6a5e39f3e533c89d30ad7d3`.
- Final live GUI click-through: not run because the Mac was locked.

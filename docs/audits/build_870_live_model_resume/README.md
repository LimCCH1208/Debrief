# Build 870 live model route and accessibility audit

## Scope

This round continued the installed-app path beyond the model-required screen:

1. open the real Codex `debrief` project;
2. connect a loopback-only OpenAI-compatible relay;
3. discover its model through `/v1/models`;
4. generate a five-quest course through the real HTTP, SSE, worker, cache, and UI path;
5. open the first quest and render its beginner lesson and exercises.

The relay used deterministic QA content, no paid provider, and transmitted no
project data outside this Mac.

## Defects found and fixed

- A configured API key without a selected model could start a guaranteed-to-fail
  LiteLLM request. Model work now requires both values.
- An empty model catalog could trap keyboard focus. The empty list now leaves the
  tab chain, the provider is the first focus target, and the list becomes
  focusable only after models arrive.
- Other-project rows depended on an embedded child widget for pointer activation.
  The native list row now owns whole-row activation while the visible command
  remains independently accessible.
- Lesson prefetch progress remained visible after content was cached. Successful
  generation now restores the real quest state and accessibility description.

## Visual evidence

- [Loopback model discovered in the installed app](01-relay-model-discovered.jpg)
- [First-quest entry animation](02-first-quest-content.jpg)
- [Generated first-quest teaching surface](03-first-quest-content.jpg)
- [Build 870 deterministic model picker](04-build-870-model-picker.png)

The first three captures are from the installed Build 869 binary during the
live acceptance that exposed the defects above. The fourth is rendered from the
Build 870 production widget after the fixes. Final Computer Use recapture was
unavailable because macOS locked after packaging; no claim is made that it ran.

## Verification

- Focused model, project-entry, curriculum, and gamification tests: 86 passed.
- Main-window, local-relay, product-flow, and lesson-quality tests: 44 passed.
- Full suite: 614 passed.
- Frozen-App package gate: exercise sandbox, quest flow, complete product flow,
  mounted-DMG launch, two install launches, and database preservation passed.
- `/Applications/debrief.app` is Build 870, passes strict code-signature checks,
  and its executable byte-matches `dist/debrief.app`.
- QA DMG: `dist/qa/debrief-0.1.0-870-arm64-local-qa.dmg`.
- SHA-256: `88186d890648e00a18320e9a5efb356483c145904a707300e6e3e82814270813`.

# Build 884 network grade recovery gate

## Result

Model retries now have one owner. `LLMRouter` explicitly disables LiteLLM's
internal retry layer and performs the configured attempts itself. This keeps
the request cap, selected model, queue events, delay, and visible retry count
aligned with the requests that actually leave debrief.

The packaged live-model gate now injects three consecutive `503` responses
during a real UI grading action. After the third attempt, the app must preserve
the learner's answer, record no wrong grade, award no XP, restore the checkpoint
to a retryable state, and expose a visible `重新判分` action. The same action is
then submitted again after relay recovery and must be graded successfully
before the existing wrong-answer repair, settlement, restart, and next-quest
checks continue.

## Verification

- Router and live-model focused tests: `12 passed`.
- Full repository suite: `628 passed`.
- QA packaging reran the same `628` tests and all packaged product smokes.
- `/Applications/debrief.app` reports Build `884` and passed normal startup,
  exercise sandbox, quest flow, product flow, and the outage/recovery route.
- QA and installed-app checks found no new native crash report for either
  `debrief` or `debrief-exercise-worker`.
- QA DMG SHA-256:
  `22b0e96bfc4b0077c4ebd16f6d5c1b9d3ae8d8af5001e6c696e6062bc7579ab8`.

## Evidence

- `01-course-map.png` shows the generated five-quest route.
- `02-network-retry.png` shows the preserved answer, zero XP, retryable quest
  state, and visible `重新判分` action after the injected outage.
- `03-repair-route.png`, `04-settlement.png`, and
  `05-restarted-course-map.png` prove the recovered request continues through
  repair, settlement, persistence, and the next unlocked quest.
- `installed-live-model.txt` records retry attempts `2/3` and `3/3`, the final
  user-facing model error, and successful completion after recovery. It contains
  no API key or Authorization header.
- `qa-manifest.json`, `qa-native-crash-gate.json`, and
  `installed-native-crash-gate.json` bind the evidence to Build 884.

The relay is a deterministic loopback OpenAI-compatible QA service. It verifies
the real HTTP, worker, UI, and persistence paths without spending provider
credits or transmitting project code.

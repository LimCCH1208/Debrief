# Build 899 model-readiness acceptance

Date: 2026-07-17

## Scope

- Require both an API key and a selected model before any model-backed task starts.
- Apply the same route-readiness rule to curriculum generation, knowledge-debt analysis, project taglines, code replay, inline replay, and daily summaries.
- Keep an imported project usable while the model route is incomplete, then resume knowledge-debt generation after model setup.

## Installed Mac walkthrough

The arm64 Build 899 app was installed at `/Applications/debrief.app` and run with isolated data.

### Incomplete route

The first launch supplied an API key but deliberately left the model empty. The app imported the sample project, opened a seven-level local fallback course map, and exposed the top-level model-selection command. No `DebtWorker`, LiteLLM provider error, traceback, or application error was logged.

### Restored route

The second launch used the same isolated project data and a loopback OpenAI-compatible QA relay. The app regenerated a five-level model-backed course map and persisted a 104-character knowledge-debt summary. The relay recorded two successful streamed requests, both routed to `debrief-qa-learning`.

## Verification

- Focused regression suite: `110 passed`.
- Full suite: `651 passed`.
- DMG packaging passed product-flow, quest-flow, exercise-sandbox, live-model, reinstall, checksum, signature, and native-crash gates.
- Installed bundle: build `899`, `arm64`, valid local signature.
- Post-walkthrough native crash gate found no new reports for `debrief` or `debrief-exercise-worker`.

## Evidence

- `01-no-model-waiting.png`: installed app remains on the course map with a visible model recovery route.
- `02-model-restored.png`: installed app after the configured relay regenerated the course.
- `visible-no-model.log`: incomplete-route startup and import log with no empty-model request.
- `visible-configured.log`: configured-route startup and course regeneration log.
- `relay-requests.jsonl`: successful streamed relay requests.
- `post-visible-native-crash-gate.json`: crash check after both visible runs.

## Residual observation

Both visible imports emitted Qt `QPainter` warnings while the project transition effect was painting. They did not produce an application error or native crash, but the transition/effect paint path remains a separate cleanup target.

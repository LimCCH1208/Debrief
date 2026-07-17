# Build 896 - model recovery persistence

## Scope

- Persist an exercise answer that is waiting for a review model.
- Restore that exact answer after the controller or app restarts.
- Resume failed course generation after the user repairs or changes the model configuration.
- Keep both model selection and manual retry available when course generation fails.

## Installed Mac acceptance

Tested `/Applications/debrief.app` with `CFBundleVersion=896` on Apple Silicon.

1. Opened `Codex` from Project Memory.
2. Opened the `debrief` project and its course map.
3. Submitted the first checkpoint with no configured model.
4. Confirmed the answer was saved and the lesson exposed `选择复盘模型`.
5. Quit and relaunched the installed app.
6. Reopened the same project and lesson.
7. Confirmed the saved answer returned directly to the model-wait state without re-entry.

Screenshots:

- `01-installed-saved-answer-model-recovery.png`: installed app immediately after submission.
- `02-restart-restored-pending-answer.png`: installed app after a full process restart.

## Automated evidence

- Full test suite: `647 passed`.
- Frozen product-flow smoke: passed from the mounted DMG.
- Quest-flow smoke: passed from the mounted DMG.
- Exercise sandbox smoke: passed from the mounted DMG.
- Live model relay and injected outage flow: passed.
- Reinstall preserved the isolated database and user-data marker.
- Post-walkthrough native crash gate: no new reports for `debrief` or `debrief-exercise-worker`.

Package:

- `debrief-0.1.0-896-arm64-local-qa.dmg`
- SHA-256: `d7c7bede8aa3c61e76424330632d3eabfc849596289471b20a5e0ad8fd868f52`
- Signature: ad hoc local QA
- Notarized: no

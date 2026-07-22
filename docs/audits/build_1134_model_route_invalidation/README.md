# Build 1134 model-route invalidation audit

## Scope

- Prevent a model catalog discovered from one API Base from surviving a switch to another official service or relay.
- Re-detect the provider in automatic mode after the endpoint changes.
- Clear a stale catalog atomically so Qt selection signals cannot write a removed model back into the field.
- Revoke endpoint-scoped project-data consent when the destination changes.
- Keep a manually selected model ID when only the API Key changes, while requiring the live catalog to be read again.

## Evidence

- Source commit: `4a0a0f80a866af7cdff0c767944276769988cffe`
- Full suite: `915 passed`
- Installed app: `/Applications/debrief.app`, build `1134`
- Installed-app product flow smoke: passed, including stale endpoint/provider invalidation.
- QA DMG: `dist/qa/debrief-0.1.0-1134-arm64-local-qa.dmg`
- SHA-256: `dbb12ac36d7bafb3ef685ab85859e2105572260a89f0c8a4b7b799a28210c1f9`
- Frozen gates: product flow, live-model recovery, separate-process resume, curriculum cache recovery, exercise sandbox, Keychain, DMG checksum, native crash, and idle power passed.

## Screenshots

- `01-live-model-catalog.png`: a relay model catalog after successful discovery.
- `02-endpoint-changed.png`: switching to the Anthropic endpoint clears the relay catalog, re-detects Claude, revokes consent, and disables save until a valid model and consent are supplied.

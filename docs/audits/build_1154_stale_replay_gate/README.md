# Build 1154 stale replay gate

Date: 2026-07-22

## Scope

This round verifies that switching the configured replay model retires an
in-flight code replay owned by the previous model. A late reply must not reach
the visible replay surface, emit a completion event, or be persisted in the
SQLite session. The selected code evidence and retry path remain available.

## Source

- Runtime fix: `65ddfeb1 Retire stale chat streams on model switch`
- Packaged acceptance gate: `9172eb9 Gate stale replay after model switches`
- Full suite: `930 passed in 23.28s`
- Compile check: `python -m compileall` passed for the packaged smoke module.

The packaged product-flow smoke uses the real `MainWindow`, `ChatPanel`,
configuration subscription, model epoch, and SQLite session. Only the delayed
network worker/thread is deterministic. It proves:

- the previous worker receives `request_stop`;
- the previous thread is interrupted and cleaned up;
- the model ownership epoch advances exactly once;
- stale controller ownership is cleared;
- the selected code line remains bound;
- a late old-model chunk and completion are neither rendered nor persisted;
- the user sees an explicit model-switch interruption receipt.

## Installed artifact

- Installed app: `/Applications/debrief.app`
- Installed build: `1154`
- QA DMG: `dist/qa/debrief-0.1.0-1154-arm64-local-qa.dmg`
- Architecture: `arm64`
- Signature: local ad-hoc
- Notarized: no
- SHA-256: `0386d4207e6a8fa4bc1537c8aad37e62877fb3a763b536bc02fd0b98a713737d`

The packaged product-flow smoke passed from both the built app and the mounted
DMG app, and passed again from the installed `/Applications` copy.

## End-to-end evidence

The installed app completed the model-backed learning flow with:

- first lesson archived and second lesson entered;
- transfer verification required and completed;
- same-process and separate-process restart recovery;
- API-key recovery;
- replay trail persistence;
- failed background prefetch suppression;
- 55 XP persisted.

The injected HTTP 503 events in the screenshots and request log are deliberate
QA outages used to verify recovery. They are not production incidents.

## Runtime gates

- Native crash gate: passed, no new reports for `debrief` or
  `debrief-exercise-worker`.
- Foreground motion idle CPU: `4.298%` of one core, limit `8%`.
- RSS: `282.219 MB` start, `282.234 MB` peak, `0.016 MB` growth.
- Keychain round-trip and cross-build gates: passed.
- Exercise sandbox, quest flow, curriculum cache recovery, DMG checksum, and
  installed-state preservation gates: passed.

## Visual check

`screenshots/01-course-map.png`, `06-code-replay-network-retry.png`, and
`07-code-replay-recovered.png` were inspected at original resolution. The
course and replay surfaces retain the approved graphite/neutral hierarchy;
there is no return to the obsolete large blue gameplay panels.

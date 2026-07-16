# Build 886 idempotent code replay retry gate

## Result

Code replay recovery is now idempotent across the visible replay ledger, the
SQLite session, and the prompt sent back to the configured model. Clicking
`重新复盘第 N 行` retries the preserved anchor without adding a second user cue.
After recovery, the stored session contains exactly one `user` row and one
`assistant` row.

Changing the selected file or line starts a new replay session. If the user
changes lines while an answer is still streaming, the completed answer remains
bound to the session that started the request instead of leaking into the new
line.

## Verification

- Focused replay, controller, product-flow, and model-flow tests: `25 passed`.
- Full repository suite: `632 passed`.
- The frozen arm64 app reran all `632` tests and its product/model smokes.
- The QA DMG passed CRC verification, mounted read-only, preserved reinstall
  data, and passed exercise, quest, product, and live-model gates.
- `/Applications/debrief.app` reports Build `886`, arm64, and repeated normal
  startup plus the four product gates from the final install path.
- The installed live UI exhausted three `503` attempts during grading and
  another three during code replay, then recovered the same line with persisted
  roles exactly `[user, assistant]`.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker`.
- QA DMG SHA-256:
  `5401b3c3bd4694f440446deadc8465f5afdb193f3288a82dc4d04451530bcc70`.

## Evidence

- `06-code-replay-network-retry.png` shows the preserved line, recoverable
  failure receipt, and visible retry command.
- `07-code-replay-recovered.png` shows the recovered three-part explanation and
  follow-up learning branches.
- `installed-live-model.txt` records the real LiteLLM/SSE failure and recovery
  lifecycle without containing a credential.
- `qa-manifest.json`, both native crash reports, and `qa-dmg.sha256` bind the
  evidence to the final Build 886 artifact.

The relay is loopback-only and deterministic. It exercises debrief's real HTTP,
SSE, Qt worker, controller, UI, prompt, and SQLite paths without transmitting a
user project or spending provider credits.

# Build 885 code replay recovery gate

## Result

Code replay now has a complete configured-model path instead of stopping at
the model picker. While a replay is running, the line command and composer are
locked. If all three provider attempts fail, the selected file, line, review
cue, and session remain intact; no partial assistant answer is persisted; and
the same command becomes the visible `重新复盘第 N 行` action. A successful
retry restores the normal command, persists one complete three-part teaching
answer, exposes the follow-up learning branches, and moves mentioned concepts
to `learning`.

The command grew from 128 x 40 to 164 x 42 and from 10 pt to 11 pt after the
first screenshot review found that the recovery label was elided. The final
installed screenshot contains the complete label at a 1288 x 820 viewport.

## Verification

- Focused replay, controller, product-flow, and model-flow tests: `58 passed`.
- Full repository suite: `630 passed`.
- The frozen app reran all `630` tests and its product/model smokes.
- The QA DMG passed CRC verification, mounted read-only, preserved reinstall
  data, and passed exercise, quest, product, and live-model gates.
- `/Applications/debrief.app` reports Build `885`, arm64, and repeated the same
  startup and four product gates from the final install path.
- The live UI gate exhausted three `503` attempts during grading and another
  three during code replay, then recovered both actions without losing state.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker`.
- QA DMG SHA-256:
  `54718047606f34b877d68f13ea793ec11ce6fefe51eb3f71cad62b033f195d84`.

## Evidence

- `06-code-replay-network-retry.png` shows the preserved line, recoverable
  error receipt, and complete `重新复盘第 1 行` command.
- `07-code-replay-recovered.png` shows the recovered answer and follow-up
  learning branches.
- `installed-live-model.txt` records the real LiteLLM/SSE retry lifecycle and
  successful continuation without containing a credential.
- `qa-manifest.json`, both native crash reports, and `qa-dmg.sha256` bind the
  evidence to the final Build 885 artifact.

The relay is loopback-only and deterministic. It exercises debrief's real
HTTP, SSE, Qt worker, controller, UI, and SQLite paths without transmitting a
user project or spending provider credits.

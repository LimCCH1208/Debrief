# Build 905 runtime-adaptive live flow

This audit is captured by `tests/test_live_model_flow_smoke.py` through the
production Qt window, controller, local OpenAI-compatible relay, macOS exercise
sandbox, curriculum cache, and SQLite learning state.

1. `01-course-map.png` - exactly one current mission is available.
2. `02-network-retry.png` - an exhausted model retry keeps the answer recoverable.
3. `03-repair-route.png` - a wrong runnable checkpoint opens a focused repair beat.
4. `04-settlement.png` - the repaired lesson settles visibly and unlocks the next route.
5. `05-restarted-course-map.png` - archive and unlock state survive restart.
6. `06-code-replay-network-retry.png` - line replay remains recoverable after an outage.
7. `07-code-replay-recovered.png` - the same code-bound replay resumes successfully.

The relay request ledger additionally asserts that at least one successful
adaptive-repair request contains bounded evidence from the local sandbox. No
raw traceback or project path is included in that evidence block.

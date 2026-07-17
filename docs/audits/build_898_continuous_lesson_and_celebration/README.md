# Build 898 acceptance

Date: 2026-07-17

## Scope

- Require every generated lesson, including Part 1, to contain continuous sections `0` through `6`.
- Give Part 1 a practical `4. 把这条判断带回你的项目` section without inventing file or line evidence.
- Let the full-screen part-completion animation end automatically before the explicit `查看下一关` action appears.

## Installed Mac walkthrough

The arm64 Build 898 app was installed in `/Applications/debrief.app` and run with isolated data plus the loopback OpenAI-compatible QA relay.

Observed results:

- The generated first lesson contained sections `0`, `1`, `2`, `3`, `4`, `5`, and `6` in order.
- Section 4 taught the learner to find the project entry point, number the execution steps, and verify each result without fabricated evidence.
- Two model-graded checkpoints awarded 20 XP.
- Archiving the lesson awarded 30 XP, for 50 XP total.
- The first lesson became `已归档`; the second became `可开始`.
- The completion animation was visible during its one-shot motion and had automatically cleared after three seconds.
- The remaining `查看下一关` action returned to the unlocked course map with one click.

## Verification

- `PYTHONPATH=. uv run pytest -q`: `648 passed`.
- Build 898 packaging gate passed the product flow, quest flow, exercise sandbox, live model relay, reinstall, DMG verification, and native crash checks.
- Post-walkthrough native crash gate found no new reports for `debrief` or `debrief-exercise-worker`.
- Installed bundle: build `898`, arm64, valid local signature.

## Evidence

- `01-completion-animation.png`: the one-shot Part 1 completion scene.
- `02-celebration-auto-dismissed.png`: the explicit next-level action after the animation clears.
- `03-first-archived-second-unlocked.png`: the course map after returning from the completion sequence.
- `visible-relay-requests.jsonl`: the packaged app's real model discovery, lesson, and grading requests.
- `visible-app.log`: the installed app walkthrough log.
- `post-walkthrough-native-crash-gate.json`: crash check after the visible walkthrough.

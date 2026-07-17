# Build 894 curriculum evidence alignment gate

## Result

The code-evidence route now inherits the current course quest instead of
opening whichever project file the generic scanner finds first. This closes a
real installed-app break found in Build 893: the `quant-New-project-2` course
started with `从 JavaScript 项目入口读懂执行顺序`, but the code page opened a
proxy-configuration shell script.

Build 894 resolves the explicit active lesson when one is open, or the course
state machine's single actionable quest when the learner is still on the map.
It opens the first valid `user_code_refs` file at its stored line, exposes the
return-to-course command, and rejects references outside the selected project.
Malformed line values from older model caches safely fall back to line 1.

## Installed walkthrough

The final `/Applications/debrief.app` Build 894 was operated through macOS
Computer Use along this route:

`Codex -> quant-New-project-2 -> 课程闯关 -> 代码证据`

The first quest remained `从 JavaScript 项目入口读懂执行顺序`. Without opening
the quest first, the code route selected
`.codex-temp/crypto-factor-lab/scripts/adaptive_parameter_lab.mjs:172`, exposed
`返回当前课程关卡`, and returned to the same 13-quest map. The previous
`scripts/ensure_clash_global_proxy_20260703.sh` context was absent. The app then
quit normally.

## Verification

- Focused course, shell, code-panel, and scanner coverage: `89 passed`.
- Full repository suite: `644 passed`.
- Build `894`, native `arm64`, installed at `/Applications/debrief.app`.
- QA product, quest, exercise, model recovery, first-import, and native crash
  gates passed.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker` during packaging or the installed walkthrough.
- QA DMG SHA-256:
  `8af28ddcb2554f6760d579b3ae44efa49d2e9699afdc5c4c74590b6441911bbb`.

## Evidence

- `rendered/01-quant-current-quest-evidence.png`: installed code page at the
  current quest's JavaScript evidence and stored line.
- `native-flow-summary.json`: course-map, file, line, return-route, and old-file
  absence assertions.
- The QA manifest, checksum, and two crash-gate reports bind the walkthrough to
  Build 894.

Developer ID signing, Apple notarization, hosted CI, and a paid-provider
request remain external release requirements.

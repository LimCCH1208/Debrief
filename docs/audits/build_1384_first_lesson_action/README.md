# Build 1384 First Lesson Action Acceptance

## Scope

- Keep the `理解 / 验证 / 归档` task rail visible after `从头学习`.
- State the next action without adding a second floating or fixed CTA.
- Exercise the production path with mouse press/release events:
  `从头学习 -> 验证 -> 开始理解检查`.

## Visible Evidence

- `01c-teaching-first.png`: teaching opens with the task rail and first explanation
  visible in the same viewport.
- `01d-validation-entry.png`: selecting `验证` reveals the teaching gate and its
  primary action.
- `debrief-build1384-installed.png`: Build 1384 starts from
  `/Applications/debrief.app` with the existing Agent-first home intact.

## Verification

- Focused lesson and live-model tests: 46 passed.
- Full package suite: 1192 passed.
- Frozen real-model course flow, restart/resume, project switch, course refresh,
  spaced review, sandbox, Keychain identity, DMG checksum, and native crash gates
  passed.
- Foreground motion gate: 1.882% of one CPU core; RSS growth 0.0 MB.
- Installed: `/Applications/debrief.app`, Build 1384.
- Previous installed build retained at
  `build/app-backups/debrief-build1380-pre1384-20260727-225919.app`.

## Source

- Branch: `codex/review-crash-and-navigation`
- Build source commit: `89e55caa77ac`
- QA DMG: `dist/qa/debrief-0.1.0-1384-arm64-local-qa.dmg`

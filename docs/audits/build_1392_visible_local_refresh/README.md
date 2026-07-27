# Build 1392 - visible local course refresh

## Problem

Build 1390 separated local source reconciliation from model generation, but the
same-project rescan still started the full project handoff overlay. The local
scan usually completed before that decorative transition finished, so the
truthful loading state existed in accessibility data but remained hidden from
the learner.

## Change

- A rescan of the current project no longer starts the project handoff overlay.
- First import and switching to another project still use the handoff.
- The visible course surface now immediately shows `本地扫描`,
  `正在更新项目证据`, and `不会向复盘模型发送请求`.

## Installed acceptance

Build 1392 was installed at `/Applications/debrief.app` over Build 1390.

Using the real `debrief` project state:

1. The home page reported two changed course evidence files.
2. `更新课程: debrief` opened the local refresh surface directly.
3. No project handoff overlay covered the state.
4. The existing 14-quest route returned after the scan.
5. The missing-credential action remained `验证 API Key`.

See `01-visible-local-refresh.jpeg` and `02-course-restored.jpeg`.

## Verification

- Transition and local-refresh tests: `190 passed`.
- Full suite before packaging: `1199 passed`.
- Full suite inside the package gate: `1199 passed`.
- Package source commit:
  `e132aac731016742ff161dbb9e33712096938a24`.
- DMG SHA-256:
  `eeecd7d59858c23283cb5f8652427f1c1cc2b3599d92fa905f88371df2f101df`.
- Packaged live-model relay, quest motion, Keychain migration, exercise sandbox,
  product flow, and native crash gates passed.
- Foreground-motion idle gate: `2.416%` of one CPU core; RSS growth `0 MB`.
- Real-state compatibility audit: 9 providers, 15 projects, discovery in
  `0.176s`, network denied, no residual process, no native crash, source and
  copied database/cache unchanged.

No real external provider credential was available. The packaged relay covers
the model branch; this installed acceptance covers the real no-credential local
refresh branch.

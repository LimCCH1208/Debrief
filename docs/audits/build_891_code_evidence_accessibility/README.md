# Build 891 code evidence accessibility gate

## Result

The installed macOS app now exposes the primary code replay surface as one
stable native accessibility group. Build 890 rendered the workspace visually,
but the macOS AX tree skipped the file index, code reader, replay input, and
send command. Build 891 names the shared splitter without changing the visual
layout or the code-review behavior.

The native AX tree from `/Applications/debrief.app` now exposes:

1. `代码证据与行级复盘工作区` as the shared split group.
2. `代码文件证据树` and `代码证据阅读器` under the code side.
3. `复盘第 1 行`, `代码证据复盘输入框`, and `发送复盘线索` under the replay side.
4. The existing practice and concept chapters after the primary workspace.

Returning from code evidence to the course map preserved the selected
`debrief` project, the first quest, and the active course navigation state.

## Verification

- Focused shell, code, and replay tests: `58 passed`.
- Full repository suite: `637 passed`.
- Build `891`, native `arm64`, installed at `/Applications/debrief.app`.
- QA DMG exercise, quest, first-import product, live-model recovery, isolated
  launch, and native crash gates passed.
- The installed App's native AX tree exposed all six required workspace and
  command labels recorded in `native-ax-summary.json`.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker` during packaging or the installed GUI walkthrough.
- QA DMG SHA-256:
  `67d01296190e7f3b8e05498c911f2907a5b7546acbcbad06e416391fe4534e8e`.

## Evidence

- `rendered/01-code-evidence-native-ax.png` is the real installed Build 891
  code evidence page used for the macOS AX walkthrough.
- `native-ax-summary.json` records the discovered workspace, controls, and
  course return checks.
- The QA manifest, checksum, and two crash-gate reports bind the walkthrough
  to Build 891.

Developer ID signing, Apple notarization, hosted CI, and a paid-provider
request remain external release requirements.

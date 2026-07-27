# Build 1390 - truthful local course refresh

## Problem

When a referenced project file changed, the installed app reused the model
generation loading state while it was only rebuilding the local project index.
Without a configured API key, the page still said that duration depended on the
selected model. That made a local recovery step look like an external model
request.

## Change

- Source-change recovery now enters a dedicated local evidence refresh state.
- The sidebar identifies the task as `本地扫描`.
- The lesson surface says that no request is sent to the review model.
- The existing model generation state is shown only when the model worker
  actually starts.
- Course structure, answers, XP, mastery, and review history are unchanged.

## Installed acceptance

Build 1390 was installed at `/Applications/debrief.app` over Build 1388.

Using the real `debrief` project state:

1. The home page reported one changed course evidence file.
2. `更新课程: debrief` opened `正在更新项目证据`.
3. The visible copy said `不会向复盘模型发送请求`.
4. The existing 14-quest course map returned after the local scan.
5. The missing-credential recovery action remained `验证 API Key`.

See `01-local-evidence-refresh.jpeg` and `02-course-restored.jpeg`.

## Verification

- Targeted controller and UI tests: `174 passed`.
- Full suite before packaging: `1197 passed`.
- Full suite inside the package gate: `1197 passed`.
- Package source commit:
  `ed86616465a8a88fb79edb7da8f7ba900b0b2071`.
- DMG SHA-256:
  `4dc6d78cce1f87963ec83d58415494c1023fe00c44342ac90789dd0830881158`.
- Packaged live-model relay, quest motion, Keychain migration, exercise sandbox,
  product flow, and native crash gates passed.
- Foreground-motion idle gate: `3.119%` of one CPU core; RSS growth `0.016 MB`.
- Real-state compatibility audit: 9 providers, 15 projects, discovery in
  `0.17s`, network denied, no residual process, no native crash, source and copy
  database/cache unchanged.

No real external provider credential was available for this round. The packaged
relay proves the model branch; the installed real-state acceptance proves the
no-credential local refresh branch.

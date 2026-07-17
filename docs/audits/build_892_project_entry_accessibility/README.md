# Build 892 project entry accessibility gate

## Result

The installed macOS app now exposes every secondary Agent project as a real
native course-entry button. The previous `QListWidget.setItemWidget()` layout
looked correct, but macOS exposed only the list rows and swallowed the embedded
`进入课程` controls. Build 892 replaces that nested list with native project
rows owned by the page's existing scroll area.

The change preserves the restrained visual layout while making both paths
work:

1. Clicking or pressing Enter on the whole project row selects the project.
2. The project-specific `进入课程` button is separately focusable and named.
3. The outer Agent page owns scrolling, so the archive no longer has a small
   nested scrollbar.

## Installed walkthrough

The real `/Applications/debrief.app` Build 892 was opened through macOS
Computer Use. Its native accessibility tree exposed these Codex project
commands:

- `进入 量化鲸鱼与美股聚合监控 课程`
- `进入 B站微积分课转NotebookLM笔记 课程`
- `进入 opencocoon 课程`

Activating the `opencocoon` command entered the project handoff, indexed 800
candidates, and opened a 14-level course map. The first available level was
`从 Python 项目入口读懂执行顺序`; later levels remained locked in order.
The App then quit normally.

## Verification

- Agent discovery tests: `14 passed`.
- Agent and main-window tests: `45 passed`.
- Import/startup regression tests: `15 passed`.
- Full repository suite: `637 passed`.
- Build `892`, native `arm64`, installed at `/Applications/debrief.app`.
- QA DMG product, quest, exercise, model recovery, first-import, and native
  crash gates passed.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker` during packaging or the installed walkthrough.
- QA DMG SHA-256:
  `7f2197208a77ea9682463a26bfdee97ee8dbc36093d568886bb1a6d7f42fb26e`.

## Evidence

- `rendered/01-codex-project-archive.png`: installed Codex project archive.
- `rendered/02-opencocoon-course-route.png`: course map reached from the
  project-specific native command.
- `native-ax-summary.json`: controls and end-to-end route assertions.
- The QA manifest, checksum, and two crash-gate reports bind the walkthrough
  to Build 892.

Developer ID signing, Apple notarization, hosted CI, and a paid-provider
request remain external release requirements.

# Build 978 Course Entry Stability Acceptance

Build 978 fixes a real installed-app freeze when an existing Codex project
opened its cached course. The process did not crash: the Qt main thread blocked
inside Python file IO while macOS mediated access to the project directory.

## Reproduction and root cause

- Build 976 and the saved Build 974 both reproduced the same timeout after
  `Codex -> 开始当前项目课程`, so the regression did not come from the new
  quest accessibility events.
- `lldb` attached to the frozen installed process and inspected the active
  `open` syscall. The exact path was
  `/Users/a1-6/Documents/debrief/pyproject.toml`.
- The cached five-lesson curriculum already had project evidence on every
  lesson, but `bind_curriculum_evidence` still called `first_code_file` and
  reopened the project manifest on the UI thread.

## Fixes

- `bind_curriculum_evidence` now returns immediately when every cached lesson
  already has `user_code_refs`; opening a complete cached course no longer
  touches the project filesystem.
- Navigation icons preload their active and inactive pixmaps. Qt paint events
  now render from memory and never perform late SVG file IO.
- The quest opening overlay and `进入关卡` command expose stable native object
  names and accessibility lifecycle events, including show, reorder, focus,
  and hide.

## Verification

- Targeted cache-path and navigation tests: passed.
- Full source suite: `787 passed`.
- Frozen product, quest, exercise sandbox, local model, injected 503 recovery,
  and cross-process resume smokes: passed.
- Mounted DMG, isolated install, data preservation, and database preservation:
  passed.
- Foreground-motion idle CPU: `4.317%` of one core; RSS growth: `0 MB`.
- Package crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed app: `CFBundleVersion=978`, arm64, valid ad-hoc QA signature.
- DMG SHA-256:
  `5bd7a26a2f0c30bb5b27c0b41cad52a08b3c8310f881f3fa4fdaaf8f922154ed`.

The installed Build 978 is running, but macOS locked before the final visible
click walkthrough. This record therefore does not claim the fresh installed
`course map -> opening beat -> lesson` screenshot acceptance yet. The package
and source gates above are complete; the desktop walkthrough remains an
explicit final check rather than being replaced by an offscreen render.

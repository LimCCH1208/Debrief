# Build 893 project entry evidence gate

## Result

The first code evidence now follows the project's declared executable entry
instead of whichever source file happens to appear first during traversal.
This closes a real teaching-context mismatch found in installed Build 892:
the `opencocoon` course began with `从 Python 项目入口读懂执行顺序`, while
the code replay page opened the Safari extension's `Resources/background.js`.

Build 893 reads the standard PEP 621 `[project.scripts]` mapping in
`pyproject.toml`, resolves its module inside the selected project, and opens
that file before conventional entry names or the existing traversal fallback.
Invalid module declarations and paths outside the project are ignored. This
does not add a second project-tree scan.

## Installed walkthrough

The real `/Applications/debrief.app` Build 893 was opened through macOS
Computer Use and followed this path:

`Codex -> opencocoon -> 课程闯关 -> 代码证据`

The course map still exposed 14 ordered quests and the first quest remained
`从 Python 项目入口读懂执行顺序`. The code page then opened
`src/opencocoon/cli.py`, derived from
`opencocoon = "opencocoon.cli:main"`. Its file tree, reader, line replay
command, and composer all shared that same source context. The App quit
normally after the walkthrough.

## Verification

- Project-scanner and code-panel tests: `23 passed`.
- Full repository suite: `641 passed`.
- Real source check resolved `/Users/a1-6/Documents/opencocoon` to
  `src/opencocoon/cli.py`.
- Build `893`, native `arm64`, installed at `/Applications/debrief.app`.
- QA DMG product, quest, exercise, model recovery, first-import, and native
  crash gates passed.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker` during packaging or the installed walkthrough.
- QA DMG SHA-256:
  `07dafad2613bf2608283a605d680c559934731b0ffb6830ea824a47e6e21ec0b`.

## Evidence

- `rendered/01-opencocoon-declared-entry.png`: installed code evidence page
  with `src/opencocoon/cli.py` selected.
- `native-flow-summary.json`: course and code-context assertions.
- The QA manifest, checksum, and two crash-gate reports bind the walkthrough
  to Build 893.

Developer ID signing, Apple notarization, hosted CI, and a paid-provider
request remain external release requirements.

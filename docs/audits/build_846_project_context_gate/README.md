# Build 846 Project Context Gate Audit

Build 846 keeps the Agent chooser as the homepage and prevents learners from
entering project-dependent surfaces before they have selected an Agent project.

## Behavior

- Before project selection, `项目记忆` remains active while `课程闯关`,
  `代码证据`, `概念账本`, `复盘轨迹`, and `重新扫描` are disabled.
- `设置` and `选择模型` remain available because they do not require project
  context.
- Disabled routes stay visible as a quiet preview of the product structure; no
  extra lock badges, dialogs, or explanatory cards were added.
- Accessibility descriptions state that the route becomes available after an
  Agent project is selected.
- Selecting the indexed Claude Code `screen-assistant` project unlocks every
  route and opens the existing 23-quest course map without rescanning.

## Evidence

- `01-agent-home-locked-routes.jpg`: real packaged startup before project
  selection.
- `02-project-selected-routes-unlocked.jpg`: the same packaged app after opening
  `screen-assistant` through Claude Code.
- Full suite: `553 passed`.
- Package: `debrief-0.1.0-846-arm64-local-qa.dmg`.
- SHA-256:
  `adcc9658cd5d67009f89ace32eb73d31f1c85716f4a2cd062be3bef3d23181a4`.
- QA gates: arm64 build, ad-hoc signing, CRC verification, exercise sandbox
  smoke, project-context quest-flow smoke, two installed launches, and database
  preservation.

Developer ID signing and Apple notarization remain external release gates.

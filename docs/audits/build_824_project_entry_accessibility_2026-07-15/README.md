# Build 824 project-entry accessibility audit

## Scope

This round fixes the last unnamed controls between an Agent source and the
course map. It does not redesign the Project Memory scene.

## Before

- The primary diagnosis action was a custom-painted `QFrame`, so macOS did not
  expose it as an actionable button.
- The remaining project cards were visible, but their `QListWidgetItem` rows
  had no accessible text or project-specific description.

## After

- The primary action is a native `QToolButton` named
  `开始当前项目课程`, with the target project in its accessible description.
- The other-project list is named `其他项目记忆` and describes how many routes
  are available.
- Every project item exposes its name, tagline, technologies, entry clues,
  last-active date, memory cues, and suggested route through Qt accessibility
  roles.
- Activating the visible `debrief` project in the packaged app reached the
  course map. With no model configured in the isolated acceptance profile, the
  flow stopped safely at `复盘路线中断` and exposed `选择复盘模型` instead of
  crashing or losing the selected project.

## Packaged macOS evidence

Build 824 was launched as an isolated, ad-hoc signed copy of the packaged app
so the acceptance run could not modify the user's live database. Agent
discovery still read the real local Agent sources.

Relevant accessibility excerpt:

```text
button 开始当前项目课程
  Description: 进入 quant-New-project-2 的课程闯关地图
list 其他项目记忆
  Description: Codex 的其他 3 个可复盘项目; 单击进入课程闯关
text 项目记忆路线: debrief
text 项目记忆路线: opencocoon
text 项目记忆路线: notebooklm-antigravity-1
```

After project activation:

```text
text: debrief /Users/a1-6/Documents/debrief
checkbox 导航: 课程闯关, Value: 1
text: 复盘路线中断
button: 选择复盘模型
```

The scene's visuals were unchanged in this accessibility-only round. The
archived image is therefore the last clean full-frame Project Memory visual
baseline; the current Build 824 frame was also inspected live during the
acceptance run.

![Project Memory visual baseline](project-memory-visual-baseline.png)

## Verification

- `tests/test_agent_discovery_view.py`: 12 passed.
- Related navigation/discovery suite: 61 passed.
- Full package gate: 522 passed.
- App version: `0.1.0 (824)`.
- DMG: `debrief-0.1.0-824-arm64-local-qa.dmg`.
- SHA-256: `287dc0790b46c7e101f3ff591d4666cd93c0e2ad854d775d805045e1b019e253`.
- DMG checksum verification: passed.
- Packaged-app Agent discovery: 9 sources / 8 projects.

## Residual risk

VoiceOver rotor grouping still needs subjective testing by a real VoiceOver
user. Formal distribution also still requires Developer ID signing and Apple
notarization.

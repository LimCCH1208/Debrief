# Build 1073 Course Accessibility Acceptance

## Scope

The Course Quest page rendered its primary actions visually, but macOS Accessibility did not expose the map, story beat, or lesson recovery controls. Keyboard navigation, VoiceOver, and native UI automation could not reliably enter or recover a lesson.

## Result

- The course map exposes one continue action, the current quest, and every locked quest with its reason.
- The story beat exposes one `进入关卡` action with the full lesson context.
- The interrupted lesson exposes one `返回课程路线`, one retry action, and one model-switch action.
- State transitions publish an accessibility reorder event so macOS receives the new control tree.
- Stale recovery widgets are cleared before loading another lesson state.

## Evidence

- `course-map-native-ax.png`: installed app, course map state.
- `quest-beat-native-ax.png`: installed app, story beat state.
- `lesson-recovery-native-ax.png`: installed app, model interruption recovery state.
- `idle-power.json`: final packaged app idle-power gate.

## Verification

- Targeted: `44 passed`
- Full suite: `867 passed`
- Product flow, live-model flow, separate-process resume, exercise sandbox, DMG install, and native crash gates passed.
- Idle gate: 2 intentional visual timers, 0.045% of one CPU core, 0 MB RSS growth.
- Installed and clicked through `/Applications/debrief.app`, Build 1073.

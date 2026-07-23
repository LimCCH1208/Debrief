# Build 1188 neutral project-switch acceptance

## Scope

- Preserve the restrained graphite, warm-white, and low-saturation visual baseline.
- Keep provider color limited to Agent identity; do not use bright blue as the page theme.
- Clear the previous project's course state before loading another project.
- Prevent a hidden quest overlay from reappearing after a project switch.

## Verification

- Full test suite: `962 passed`
- Installed app: `/Applications/debrief.app`, Build `1188`
- Strict code-signature verification: passed
- Packaged live-model flow: passed
- Installed real-project live-model flow: passed
- Real project evidence: 5 lessons and 5 evidence-backed lessons
- Project-switch isolation: passed
- Switched project starts at lesson 1: passed
- Original project restoration: passed
- Native crash gate: passed
- Foreground motion CPU: `0.612%` of one core

Structured results are in `journey.json` and `backend-journey.json`.

## Visual evidence

- `screenshots/00b-agent-project-entry.png`: Agent project entry using the neutral baseline.
- `screenshots/01-course-map.png`: course route without broad blue theming.
- `screenshots/07c-agent-return.png`: return to the Agent project list.
- `screenshots/07d-project-switch-course.png`: switched project begins at lesson 1 with no stale overlay.
- `screenshots/07e-original-project-restored.png`: original project context is restored.

## Commits

- `5e32f4ad` Reset course view when switching projects
- `7ff20cd8` Discard hidden quest overlays on project switch

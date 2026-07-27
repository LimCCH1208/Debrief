# Build 1334 Inline Model Recovery

- Date: 2026-07-27
- Git commit: `affa42d`
- Installed app: `/Applications/debrief.app`
- Build: `1334`

## Physical click-through

1. Opened the persisted `debrief` course from the Agent homepage.
2. Confirmed the course map showed `查看第 1 关` instead of opening model settings.
3. Clicked the first quest and reached an inline API Key recovery state.
4. Clicked `重新验证 API Key` and confirmed the unified model picker opened.
5. Cancelled the picker and confirmed the same lesson context remained visible.

No credential was entered and no project content was sent to an external service.

## Evidence

- `01-inline-api-key-recovery.jpeg`

## Gates

- Focused curriculum and shell suite: `255 passed`
- Full source suite: `1173 passed`
- Package source matched Git HEAD.
- Product flow smoke passed.
- Live model flow and separate-process resume passed.
- Course refresh retained progress and history.
- Cross-build Keychain identity gate passed.
- Native crash gate passed.
- Idle power gate passed: `1.869%` of one core, `0.0 MB` RSS growth.
